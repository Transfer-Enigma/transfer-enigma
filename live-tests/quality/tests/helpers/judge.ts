import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

import { isValidResult, Result } from "./report";

const MUSE_MODEL = "opencode/muse-ember-1.1-free";
const DEFAULT_VISUAL_MODEL = "opencode/mimo-v2.6-flash-free";
const FALLBACK_VISUAL_MODELS = ["opencode/nemotron-3.5-super-vl-free", "opencode/deepseek-v4.1-flash-free"];
const SCREENSHOT_BUDGET_MS = 120_000;
const PROBE_TIMEOUT_MS = 30_000;

export interface VisualJudgement {
    result: Result;
    comment?: string;
    model?: string;
}

const KNOWN_VISUAL_MODELS = [MUSE_MODEL, DEFAULT_VISUAL_MODEL, ...FALLBACK_VISUAL_MODELS];

export interface JudgeOptions {
    probeImagePath?: string;
    probeCode?: string;
    candidates?: string[];
    stateFilePath?: string;
    logFilePath?: string;
}

interface JudgeState {
    model?: string;
}

interface RunOutcome {
    stdout: string;
    failure: string;
    timedOut: boolean;
    durationMs: number;
    started: boolean;
}

let learnedModel: string | undefined;

export async function judgeScreenshot(
    screenshotPath: string,
    step: string,
    expectation: string,
    options: JudgeOptions = {},
): Promise<VisualJudgement> {
    const prompt = buildPrompt(step, expectation);
    const deadline = Date.now() + SCREENSHOT_BUDGET_MS;
    let lastFailure = "No capable visual judge model configured";

    const baseCandidates = options.candidates ?? candidateModels(options);
    const envModel = process.env.LIVE_VISUAL_MODEL?.trim() || undefined;
    const preferred = envModel
        ?? (learnedModel && baseCandidates.includes(learnedModel) ? learnedModel : undefined);
    const candidates = preferred && baseCandidates.includes(preferred)
        ? [preferred, ...baseCandidates.filter((model) => model !== preferred)]
        : baseCandidates;

    for (const model of candidates) {
        if (deadline - Date.now() <= 1_000) {
            break;
        }

        const outcome = await runJudge(model, screenshotPath, prompt, deadline);
        logJudge(options, `step=${step} model=${model} duration=${outcome.durationMs}ms timedOut=${outcome.timedOut} ${outcome.failure ? `failure=${outcome.failure}` : "ok"}`);
        if (outcome.failure) {
            lastFailure = outcome.failure;
            continue;
        }

        const judgement = parseJudgement(outcome.stdout);
        if (!judgement) {
            lastFailure = `Visual judge (${model}) returned unparsable output: ${truncate(lastOutputLine(outcome.stdout))}`;
            continue;
        }

        learnedModel = model;
        saveState(options.stateFilePath, model);
        return { ...judgement, model };
    }

    return { result: "WARNING", comment: lastFailure };
}

export async function probeCandidates(options: JudgeOptions): Promise<string[]> {
    const candidates = candidateModels(options);
    if (!options.probeImagePath || !options.probeCode) {
        return candidates;
    }

    const prompt = [
        "Look at the attached image. It shows a two-digit number.",
        "Reply with ONLY a JSON object like {\"code\": \"42\"} and nothing else.",
        "Do not call any tools.",
    ].join("\n");

    const capable: string[] = [];
    for (const model of candidates) {
        const outcome = await runJudge(model, options.probeImagePath, prompt, Date.now() + PROBE_TIMEOUT_MS);
        const detected = extractProbeCode(outcome.stdout, options.probeCode);
        const ok = !outcome.failure && detected === options.probeCode;
        if (ok) {
            capable.push(model);
        }
        logJudge(options, `probe model=${model} duration=${outcome.durationMs}ms timedOut=${outcome.timedOut} detected=${detected ?? "none"} capable=${ok}${outcome.failure ? ` failure=${outcome.failure}` : ""}`);
    }
    if (capable.length === 0) {
        logJudge(options, "probe no capable visual judge model found");
    } else {
        learnedModel = capable[0];
    }
    return capable;
}

function candidateModels(options: JudgeOptions): string[] {
    const preferred = process.env.LIVE_VISUAL_MODEL?.trim();
    const sticky = learnedModel ?? loadState(options.stateFilePath)?.model;
    const models = [preferred, sticky, MUSE_MODEL, DEFAULT_VISUAL_MODEL, ...FALLBACK_VISUAL_MODELS]
        .filter((model): model is string => Boolean(model));
    return [...new Set(models)];
}

async function runJudge(
    model: string,
    screenshotPath: string,
    prompt: string,
    deadlineMs: number,
): Promise<RunOutcome> {
    const attempts: string[][] = [
        ["run", "-m", model, `--file=${screenshotPath}`, prompt],
        ["--standalone", "run", "-m", model, `--file=${screenshotPath}`, prompt],
    ];

    let last: RunOutcome | undefined;
    for (const args of attempts) {
        const remainingMs = deadlineMs - Date.now();
        if (remainingMs <= 1_000) {
            break;
        }
        const outcome = await runJudgeOnce(model, screenshotPath, prompt, remainingMs, args);
        last = outcome;
        if (!outcome.failure) {
            return outcome;
        }
        if (outcome.timedOut || !outcome.started) {
            break;
        }
    }
    return last ?? {
        stdout: "",
        failure: `Visual judge (${model}) had no time left`,
        timedOut: true,
        durationMs: 0,
        started: true,
    };
}

function runJudgeOnce(
    model: string,
    screenshotPath: string,
    prompt: string,
    timeoutMs: number,
    argsOverride?: string[],
): Promise<RunOutcome> {
    return new Promise((resolve) => {
        const opencodeBin = process.env.OPENCODE_BIN?.trim() || "opencode";
        const args = argsOverride ?? ["run", "-m", model, `--file=${screenshotPath}`, prompt];
        const startedAt = Date.now();
        const child = spawn(opencodeBin, args);
        let stdout = "";
        let stderr = "";
        let timedOut = false;
        let settled = false;
        let killTimer: ReturnType<typeof setTimeout> | undefined;

        const settle = (partial: Partial<RunOutcome> & { failure: string }) => {
            if (settled) {
                return;
            }
            settled = true;
            clearTimeout(timer);
            if (killTimer) {
                clearTimeout(killTimer);
            }
            resolve({
                stdout,
                timedOut,
                started: partial.started ?? true,
                durationMs: Date.now() - startedAt,
                failure: partial.failure,
            });
        };

        const timer = setTimeout(() => {
            timedOut = true;
            child.kill("SIGTERM");
            killTimer = setTimeout(() => {
                child.kill("SIGKILL");
                const tail = truncate(stderr.trim().split("\n").slice(-3).join(" "), 200);
                settle({
                    failure: `Visual judge (${model}) timed out after ${timeoutMs}ms${tail ? `; stderr: ${tail}` : ""}`,
                });
            }, 5_000);
        }, timeoutMs);

        child.stdout?.on("data", (chunk: Buffer) => {
            stdout += chunk.toString();
        });
        child.stderr?.on("data", (chunk: Buffer) => {
            stderr += chunk.toString();
        });
        child.on("error", (error) => {
            settle({ failure: `Visual judge (${model}) failed to start: ${error.message}`, started: false });
        });
        child.on("close", (code) => {
            if (timedOut) {
                const tail = truncate(stderr.trim().split("\n").slice(-3).join(" "), 200);
                settle({
                    failure: `Visual judge (${model}) timed out after ${timeoutMs}ms${tail ? `; stderr: ${tail}` : ""}`,
                });
                return;
            }

            const output = stripAnsi(`${stdout}\n${stderr}`).trim();
            if (code !== 0) {
                settle({ failure: `Visual judge (${model}) exited with code ${code}: ${truncate(output)}` });
                return;
            }

            settle({ failure: "" });
        });
    });
}

function parseJudgement(stdout: string): VisualJudgement | undefined {
    for (const parsed of jsonCandidates(stdout)) {
        if (!parsed || typeof parsed !== "object") {
            continue;
        }
        const record = parsed as { result?: unknown; comment?: unknown };
        if (!isValidResult(record.result)) {
            continue;
        }
        const comment = typeof record.comment === "string" && record.comment.trim()
            ? truncate(stripAnsi(record.comment).trim(), 500)
            : undefined;
        return { result: record.result, comment };
    }
    return undefined;
}

function extractProbeCode(stdout: string, expectedCode: string): string | undefined {
    if (stripAnsi(stdout).trim() === expectedCode) {
        return expectedCode;
    }
    for (const parsed of jsonCandidates(stdout)) {
        if (!parsed || typeof parsed !== "object") {
            continue;
        }
        const code = (parsed as { code?: unknown }).code;
        if (typeof code === "string" && code.trim() === expectedCode) {
            return code.trim();
        }
    }
    return undefined;
}

function* jsonCandidates(output: string): Generator<unknown> {
    const clean = stripAnsi(output);
    for (let start = 0; start < clean.length; start += 1) {
        if (clean[start] !== "{") {
            continue;
        }
        const end = findJsonObjectEnd(clean, start);
        if (end === undefined) {
            continue;
        }
        try {
            yield JSON.parse(clean.slice(start, end + 1));
        } catch {
            // Not a JSON object at this position; keep scanning.
        }
    }
}

function findJsonObjectEnd(text: string, start: number): number | undefined {
    let depth = 0;
    let inString = false;
    let escaped = false;
    for (let index = start; index < text.length; index += 1) {
        const char = text[index];
        if (inString) {
            if (escaped) {
                escaped = false;
            } else if (char === "\\") {
                escaped = true;
            } else if (char === "\"") {
                inString = false;
            }
            continue;
        }
        if (char === "\"") {
            inString = true;
        } else if (char === "{") {
            depth += 1;
        } else if (char === "}") {
            depth -= 1;
            if (depth === 0) {
                return index;
            }
        }
    }
    return undefined;
}

function loadState(stateFilePath?: string): JudgeState | undefined {
    if (!stateFilePath) {
        return undefined;
    }
    try {
        const parsed = JSON.parse(fs.readFileSync(stateFilePath, "utf8")) as JudgeState;
        if (typeof parsed.model !== "string") {
            return undefined;
        }
        const allowed = new Set(KNOWN_VISUAL_MODELS);
        const preferred = process.env.LIVE_VISUAL_MODEL?.trim();
        if (preferred) {
            allowed.add(preferred);
        }
        return allowed.has(parsed.model) ? parsed : undefined;
    } catch {
        return undefined;
    }
}

function saveState(stateFilePath: string | undefined, model: string): void {
    if (!stateFilePath) {
        return;
    }
    try {
        fs.mkdirSync(path.dirname(stateFilePath), { recursive: true });
        fs.writeFileSync(stateFilePath, `${JSON.stringify({ model, updatedAt: new Date().toISOString() })}\n`, "utf8");
    } catch {
        // The in-memory learned model still applies to the rest of this run.
    }
}

function logJudge(options: JudgeOptions, message: string): void {
    const line = `[judge] ${message}`;
    // eslint-disable-next-line no-console
    console.log(line);
    if (options.logFilePath) {
        try {
            fs.appendFileSync(options.logFilePath, `${line}\n`, "utf8");
        } catch {
            // Logging must never break judging.
        }
    }
}

function buildPrompt(step: string, expectation: string): string {
    return [
        `You are reviewing a screenshot of the Transfer Enigma web application page for the step "${step}".`,
        `Expected page state: ${expectation}`,
        "Inspect the screenshot for blank screens, error messages, broken layout, missing key content or visual defects.",
        "Do not call any tools; answer directly.",
        "Return ONLY a JSON object with no markdown fences and no extra text.",
        "The JSON object must have:",
        "\"result\": one of GOOD, NORMAL, WARNING, ERROR, CRITICAL.",
        "- GOOD: page looks correct and complete.",
        "- NORMAL: acceptable, only minor cosmetic imperfections.",
        "- WARNING: suspicious or uncertain, but not clearly broken.",
        "- ERROR: clearly broken, error state or missing essential content.",
        "- CRITICAL: blank page, crashed application or unusable page.",
        "\"comment\": optional short explanation.",
    ].join("\n");
}

function lastOutputLine(output: string): string {
    const lines = stripAnsi(output).trim().split("\n").filter(Boolean);
    return lines[lines.length - 1] ?? "";
}

function stripAnsi(value: string): string {
    return value.replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "");
}

function truncate(value: string, maxLength = 300): string {
    const compact = value.replace(/\s+/g, " ").trim();
    if (compact.length <= maxLength) {
        return compact;
    }
    return `${compact.slice(0, maxLength - 3)}...`;
}
