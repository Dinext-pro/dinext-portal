module.exports = {
	trashAssetsBeforeRuns: false,
	includeShadowDom: true,
	defaultCommandTimeout: 120000,
	pageLoadTimeout: 120000,
	requestTimeout: 180000,
	responseTimeout: 180000,
	viewportWidth: 1440,
	viewportHeight: 900,
	video: false,
	retries: {
		runMode: 0,
		openMode: 0,
	},
	e2e: {
		setupNodeEvents(on, config) {
			const { execFileSync } = require("node:child_process");
			const path = require("node:path");
			const site = process.env.FRAPPE_SITE || "localhost";
			const run = (method, args = [], timeout = 180000) => {
				const output = execFileSync("bench", ["--site", site, "execute", method, ...args], {
					cwd: process.env.FRAPPE_BENCH_DIR || path.resolve(__dirname, "../.."), encoding: "utf8", timeout,
					env: { ...process.env, DEV_SERVER: "1" },
				});
				return JSON.parse(output.trim().split("\n").at(-1));
			};
			const runFixture = (method, module, timeout, args = []) => {
				const url = run("frappe.utils.get_site_url", ["--args", JSON.stringify([site])]);
				if (new URL(url).origin !== new URL(config.baseUrl).origin) {
					throw new Error("The Cypress base URL must match the local fixture site.");
				}
				const benchArgs = args.length ? ["--args", JSON.stringify(args)] : [];
				return run(`dinext_portal.tests.${module}.${method}`, benchArgs, timeout);
			};
			on("task", {
				portalCabinetSeed: () => runFixture("seed", "portal_cabinet_ui"),
				portalRecordsSeed: () => runFixture("seed", "portal_cabinet_ui", 180000, [1]),
				leavePlanningSeed: () => runFixture("seed", "portal_cabinet_ui", 300000, [1, 1]),
				leavePlanningAdvance: (key) => runFixture("advance_notice", "portal_cabinet_ui", 180000, [key]),
				portalCabinetCleanup: (key) => runFixture("cleanup", "portal_cabinet_ui", 180000, [key]),
				portalDeskSeed: () => runFixture("seed", "portal_desk_ui"),
				organizationChartSeed: () => runFixture("seed", "organization_chart_ui"),
				organizationChartWidgetSeed: () => runFixture("seed", "organization_chart_ui", 180000, [true]),
				organizationChartCleanup: (run) => runFixture("cleanup", "organization_chart_ui", 180000, [run]),
				portalDeskCleanup: () => runFixture("cleanup", "portal_desk_ui"),
				portalDeskOrdinaryNotes: () => runFixture("ordinary_notes", "portal_desk_ui"),
				portalDeskSetPublic: (args) => run("dinext_portal.tests.portal_desk_ui.set_public",
					["--args", JSON.stringify(args)]),
				corporateNewsSeed: () => runFixture("seed", "corporate_news_ui"),
				corporateNewsWidgetSeed: () => runFixture("seed_widget", "corporate_news_ui"),
				corporateNewsCleanup: () => runFixture("cleanup", "corporate_news_ui"),
				corporateNewsPublishUrgent: () => runFixture("publish_urgent", "corporate_news_ui"),
				corporateNewsWithdrawUrgent: () => runFixture("withdraw_urgent", "corporate_news_ui"),
				myCompanySeed: () => runFixture("seed", "my_company_ui"),
				myCompanyCleanup: (run) => runFixture("cleanup", "my_company_ui", 180000, [run]),
				myCompanyResetPersonalLayout: (run) => runFixture("reset_personal_layout", "my_company_ui", 180000, [run]),
				myCompanyResetSharedLayout: (run) => runFixture("reset_shared_layout", "my_company_ui", 180000, [run]),
				myCompanyHideAnniversaries: (run) => runFixture("hide_anniversaries", "my_company_ui", 180000, [run]),
			});
			return config;
		},
		baseUrl: "http://localhost:8000",
		specPattern: "cypress/integration/**/*.js",
		supportFile: "cypress/support/e2e.js",
		testIsolation: true,
	},
};
