import fs from "node:fs";
import path from "node:path";
import type { ApprovalItem } from "./types.ts";

export class ApprovalGate {
  private readonly storePath?: string;
  private queue: ApprovalItem[] = [];

  constructor(storePath?: string) {
    this.storePath = storePath;
    this.load();
  }

  private load(): void {
    if (!this.storePath || !fs.existsSync(this.storePath)) {
      return;
    }
    try {
      const raw = fs.readFileSync(this.storePath, "utf-8");
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        this.queue = parsed as ApprovalItem[];
      }
    } catch {
      this.queue = [];
    }
  }

  private save(): void {
    if (!this.storePath) return;
    fs.mkdirSync(path.dirname(this.storePath), { recursive: true });
    fs.writeFileSync(this.storePath, JSON.stringify(this.queue, null, 2), "utf-8");
  }

  enqueue(area: string, description: string): ApprovalItem {
    const item: ApprovalItem = {
      id: `apr_${this.queue.length + 1}`,
      area,
      description,
      status: "pending",
      createdAt: new Date().toISOString(),
    };
    this.queue.push(item);
    this.save();
    return item;
  }

  listPending(): ApprovalItem[] {
    return this.queue.filter((item) => item.status === "pending");
  }

  getById(id: string): ApprovalItem | undefined {
    return this.queue.find((entry) => entry.id === id);
  }

  approve(id: string): boolean {
    const item = this.getById(id);
    if (!item) return false;
    item.status = "approved";
    item.decidedAt = new Date().toISOString();
    this.save();
    return true;
  }

  reject(id: string): boolean {
    const item = this.getById(id);
    if (!item) return false;
    item.status = "rejected";
    item.decidedAt = new Date().toISOString();
    this.save();
    return true;
  }

  isApproved(id: string): boolean {
    return this.getById(id)?.status === "approved";
  }
}
