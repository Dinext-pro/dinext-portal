import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { matchesGlob } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import config from "../cypress.config.js";

test("Cypress discovers each Portal spec and resolves its named tasks", () => {
	const directory = fileURLToPath(new URL("../cypress/integration/", import.meta.url));
	const files = readdirSync(directory).filter((name) => name.endsWith(".js"));
	assert.ok(files.length);
	const tasks = {};
	config.e2e.setupNodeEvents((event, handlers) => {
		if (event === "task") Object.assign(tasks, handlers);
	}, config.e2e);
	for (const name of files) {
		assert.ok(matchesGlob("cypress/integration/" + name, config.e2e.specPattern), name);
		const source = readFileSync(directory + name, "utf8");
		for (const [, task] of source.matchAll(/cy\.task\(["']([^"']+)["']/g)) {
			assert.equal(typeof tasks[task], "function", task);
		}
	}
});
