import fs from "node:fs";
import path from "node:path";

export const RESULTS = ["GOOD", "NORMAL", "WARNING", "ERROR", "CRITICAL"] as const;
export type Result = (typeof RESULTS)[number];

export interface ReportRow {
    step: string;
    screenshot: string;
    result: Result;
    comment?: string;
}

export const BLOCKING_RESULTS: ReadonlySet<Result> = new Set(["ERROR", "CRITICAL"]);

export function isBlockingResult(result: string): result is Result {
    return BLOCKING_RESULTS.has(result as Result);
}

export function isValidResult(value: unknown): value is Result {
    return typeof value === "string" && (RESULTS as readonly string[]).includes(value);
}

export class ReportWriter {
    readonly reportDir: string;
    readonly screenshotsDir: string;
    readonly csvPath: string;
    private readonly rows: ReportRow[] = [];

    constructor(projectRoot: string) {
        this.reportDir = path.join(projectRoot, "report");
        this.screenshotsDir = path.join(this.reportDir, "screenshots");
        this.csvPath = path.join(this.reportDir, "report.csv");
        fs.mkdirSync(this.screenshotsDir, { recursive: true });
        this.flush();
    }

    screenshotRelativePath(fileName: string): string {
        return path.posix.join("screenshots", fileName);
    }

    screenshotAbsolutePath(fileName: string): string {
        return path.join(this.screenshotsDir, fileName);
    }

    add(row: ReportRow): void {
        this.rows.push(row);
        this.flush();
    }

    flush(): void {
        const lines = ["step,screenshot,result,comment"];
        for (const row of this.rows) {
            lines.push([
                escapeCsv(row.step),
                escapeCsv(row.screenshot),
                escapeCsv(row.result),
                escapeCsv(row.comment ?? ""),
            ].join(","));
        }
        fs.writeFileSync(this.csvPath, `${lines.join("\n")}\n`, "utf8");
    }

    blockingRows(): ReportRow[] {
        return this.rows.filter(row => isBlockingResult(row.result));
    }

    allRows(): ReportRow[] {
        return [...this.rows];
    }
}

function escapeCsv(value: string): string {
    if (/[",\n\r]/.test(value)) {
        return `"${value.replace(/"/g, "\"\"")}"`;
    }
    return value;
}
