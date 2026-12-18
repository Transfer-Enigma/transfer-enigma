import { spawnSync } from "node:child_process";

import { isValidResult, Result } from "./report";

const DEFAULT_VISUAL_MODEL = "opencode/nemotron-3.5-super-vl-free";
const JUDGE_TIMEOUT_MS = 180_000;

export interface VisualJudgement {
    result: Result;
    comment?: string;
}

function buildPrompt(step: string, expectation: string): string {
    return [
        `You are reviewing a screenshot of the Transfer Enigma web application page for the step "${step}".`,
        `Expected page state: ${expectation}`,
        "Inspect the screenshot for blank screens, error messages, broken layout, missing key content or visual defects.",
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

function extractJsonObject(output: string): unknown {
    const start = output.indexOf("{");
    const end = output.lastIndexOf("}");
    if (start < 0 || end <= start) {
        return undefined;
    }
    try {
        return JSON.parse(output.slice(start, end + 1));
    } catch {
        return undefined;
    }
}

export function judgeScreenshot(
    screenshotPath: string,
    step: string,
    expectation: string,
): VisualJudgement {
    const model = process.env.LIVE_VISUAL_MODEL?.trim() || DEFAULT_VISUAL_MODEL;
    const opencodeBin = process.env.OPENCODE_BIN?.trim() || "opencode";
    const prompt = buildPrompt(step, expectation);

    const run = spawnSync(
        opencodeBin,
        ["run", "--standalone", "-m", model, "--file", screenshotPath, prompt],
        {
            encoding: "utf8",
            timeout: JUDGE_TIMEOUT_MS,
            maxBuffer: 20 * 1024 * 1024,
        },
    );

    if (run.error) {
        return {
            result: "WARNING",
            comment: `Visual judge failed to start: ${run.error.message}`,
        };
    }

    const output = `${run.stdout ?? ""}\n${run.stderr ?? ""}`.trim();
    if (run.status !== 0) {
        return {
            result: "WARNING",
            comment: `Visual judge exited with code ${run.status}: ${truncate(output)}`,
        };
    }

    const parsed = extractJsonObject(run.stdout ?? "");
    if (!parsed || typeof parsed !== "object") {
        return {
            result: "WARNING",
            comment: `Visual judge returned unparsable output: ${truncate(output)}`,
        };
    }

    const record = parsed as { result?: unknown; comment?: unknown };
    if (!isValidResult(record.result)) {
        return {
            result: "WARNING",
            comment: `Visual judge returned invalid result: ${truncate(output)}`,
        };
    }

    const comment = typeof record.comment === "string" && record.comment.trim()
        ? truncate(record.comment.trim(), 500)
        : undefined;

    return { result: record.result, comment };
}

function truncate(value: string, maxLength = 300): string {
    const compact = value.replace(/\s+/g, " ").trim();
    if (compact.length <= maxLength) {
        return compact;
    }
    return `${compact.slice(0, maxLength - 3)}...`;
}
