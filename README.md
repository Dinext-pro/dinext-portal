[Русский](README.ru.md)

<!-- dinext-presentation:start -->
<p align="center">
  <a href="https://dinext.pro"><img src="docs/assets/readme/dinext-logo.png" alt="Dinext" width="128"></a>
</p>
<h1 align="center">Dinext Portal</h1>

<hr>

<p align="center">Employee and team workspaces, corporate news and the organization chart in Dinext.</p>

<p align="center">
  <img src="https://dinext-screenshots.ikhmel.chatgpt.site/originals/portal-analytics-en-light-65ccdd1211.png" alt="Dinext Portal analytics" width="960">
</p>
<p align="center"><sub>Dinext Portal analytics</sub></p>

<p align="center">
  <a href="https://dinext.pro">Website</a> · <a href="https://docs.dinext.ru">Documentation</a>
</p>
<!-- dinext-presentation:end -->

# Dinext Portal

This Frappe application connects employee and manager workspaces. It requires ERPNext and [Dinext Common](https://github.com/Dinext-pro/dinext-common/tree/develop) on compatible Frappe v15 branches. Common provides Dashboard, Workflow, access control and Desk search. HRMS adds leave management and Helpdesk adds tickets. Install Portal on each site that needs it.

## New installation

Run these commands from Bench. Replace `example.local` with the site name and skip fetching apps already on the bench. These examples use development branches.

```bash
bench get-app --branch develop https://github.com/Dinext-pro/dinext-common.git
bench get-app --branch develop https://github.com/Dinext-pro/dinext-portal.git
bench --site example.local install-app dinext_common
bench --site example.local install-app dinext_portal
bench build --apps dinext_common,dinext_portal
bench --site example.local clear-cache
```

On first installation, Frappe places Portal immediately after Common in the hook resolution order so existing Desk extensions keep their priority. Administrators can change the order in Installed Applications. Later migrations preserve that choice.

## Upgrade from the portal in Common

Complete migrations on the previous Common version. Record the app revisions, scheduler state, module owner and counts of articles, ratings, leave requests and layouts. Run `bench --site example.local backup --with-files`. Enable maintenance mode, pause scheduling and drain the queues. Coordinate all sites that share the bench and use the old module.

Update Common and any installed project, timesheet and workload apps to matching revisions. Fetch Portal with `bench get-app --branch develop https://github.com/Dinext-pro/dinext-portal.git`. Transfer ownership before the first migration. Use `--force` only when adopting the existing standard Dinext Portal module owned by Common.

```bash
bench --site example.local install-app dinext_portal --force
bench --site example.local migrate
bench --site example.local migrate
bench build --apps dinext_common,dinext_portal
bench --site example.local clear-cache
```

Verify the new Module Def owner `dinext_portal`, permissions, layouts, records, a single staff search provider and the jobs `delivery.dispatch_due` and `leave.reconcile_pending`. Existing jobs retain history and their stopped flags. Adoption skips starter catalogs and the welcome article. Restart processes and restore the original site and scheduler settings. If data differs, keep the site in maintenance, restore the previous app versions, database and both file archives, rebuild and repeat verification.

## Integration

Register widgets with `dinext_dashboard_providers`. Check for `dinext_portal` in `frappe.get_installed_apps()` before importing `dinext_portal.integrations`. It exports `registry`, `widgets`, `data`, `read`, `readable_fields` and `item_limit`. Providers retain responsibility for calculations and source record permissions.

## Features

### Corporate Portal

Open **Settings → Corporate Portal** as a System Manager or Workspace Manager. **Cabinets** links to **My Cabinet**, **My Team** and **My Company**. Employee directory, search and attendance cards appear according to the installed features and your permissions.

Choose **Edit Shared Dashboard** from the workspace menu to arrange cards, add permitted links or widgets, set their roles or disable them. Open the corresponding cabinet to edit its own layout. The [Dashboard guide](https://github.com/Dinext-pro/dinext-common/blob/develop/docs/dashboard.md) covers shared layouts, personal copies and the widget catalog.

### Organization chart in Dinext Portal

Open `/app/dinext-org-chart` in Desk. The chart shows ERPNext companies, branches and departments, with employee portraits, designations and reporting lines from `Employee.reports_to`.

- Use the multi-select filters for company, branch, department, designation and employee. The level selector controls which types of cards appear.
- Choose **Copy Chart Link** from the page menu to share the current filters, levels and orientation. Each viewer sees records according to their permissions.
- Expand branches, pan and zoom with the toolbar and miniature navigator, or download the current view as a PNG.

System Managers can open **Dinext Organization Chart Settings** to use a readable staff directory. The directory must link to `Employee`. Map its display name, designation and photo fields as needed. With the directory field empty, the chart uses the standard Employee permissions.

### Employee and manager cabinets

Open **My Cabinet** or **My Team** from the Desk sidebar. The Dinext Portal Workspaces provide separate widgets for personal payroll, leave, training and Helpdesk requests, and for team leave, approvals, goals and feedback.

Both default desktop layouts start with a full-width profile. **My Cabinet** then shows your main goal and task deadlines. **My Team** places **Team Today** beside absence approvals and 360° feedback. Both pages show utilization next to working hours when available. The utilization chart starts with the selected reporting month. On a phone, the cards stack. Add **My Approvals**, **Team Calendar**, or **Salary Slips** from the widget catalog.

Workspace roles control who can open each cabinet. The team timeline shows approved HRMS leave for permitted reports. For companies using legacy plans, select an optional **Leave Plan DocType** with an Employee link and From Date and To Date fields in the timeline widget. Use the widget editor to set periods, leave types or saved calendar views. To add a service catalog, choose its Workspace in a cabinet action widget or add a **Navigation Card**.

**My Cabinet** shows leave balances and the next matching absence, quarterly earnings, training, calendar events and requests. When Energy Points are enabled, the balance comes from the Frappe profile. Monthly change, weekly activity and recent achievements use readable entries in `Energy Point Log`. Select any **My Calendar** row to open the event. Readers can view its details in a dialog if their Desk role lacks the Event form route. The widget respects Event permissions and recurrence rules. Set the category, period and record limit in the widget.

**My Requests** uses the colors configured in `HD Ticket Status` for ticket rows and counts. Select one or more values in the **Statuses** and **Priorities** settings. A request must match at least one value in each field you fill in. Click a status count to narrow the list to that status. Click it again to restore the list based on your saved filters.

In **My Team**, **Absence Approvals** combines pending leave decisions from Dinext Workflow and HRMS and counts each document once. Feedback has its own queue. **Team Today** shows team size, current absences and the busiest leave date. Each permitted team member appears once with a photo, available work details and approved leave. Return dates use the employee's holiday list when available. The record limit and leave window are configurable. The separate leave timeline starts at four weeks and switches to a year. Training and employee events use the viewer's team scope and existing permissions.

Use the Dashboard editor to change titles, descriptions, visibility, sources, periods and layout. Cards set to **Fit Height to Content** grow with the data they display. Saved positions and sizes take precedence. The following apps contribute widgets through `dinext_dashboard_providers` when installed together with a compatible version of Dinext Common.

| App | Widgets and source records |
| --- | --- |
| Dinext Goals | Personal goal, tree and team risks from `Dinext Goal` |
| Dinext Timesheets | Working time and utilization from `Worker`, `Worker Utilization Table` and `User Timesheet`. Only approved timesheets contribute to actual utilization. |
| Dinext Project Workload Assignment | Weekly capacity and forecast from Projects Workload Report |
| Dinext Projects | Upcoming and overdue `Task` and `Issue` assignments from `ToDo` |

#### Leave planning

In **My Cabinet**, open **New Leave Application**, select a leave type and dates, then save the draft. Choose **Request Leave Plan Approval** or **Request Unplanned Leave** from the Dinext Workflow actions. **Leave History** lists all your requests, including drafts.

| When | Action |
| --- | --- |
| Scheduled leave starts in 14 calendar days or more | The designated approver agrees to the plan. This keeps the balance intact. The employee can confirm the dates at any time to send the same application for final approval. |
| Fewer than 14 days remain | Employees can request final approval directly. If a plan is already awaiting the approver, the next reconciliation offers **Approve and Submit Leave**. An already agreed plan still needs employee confirmation. |
| Unplanned or other absence | The approver makes a final decision in one step. |
| Dates need to change | The approver can **Return Leave for Revision** with a mandatory comment. The employee can also choose **Revise Leave Dates**. Save the new dates and request final approval directly or resubmit the plan if time permits. |

Employees can withdraw unposted requests to release the dates and keep the history. Only the approver's final decision submits the application, updates attendance and creates the HRMS ledger entry. The manager's queue shows current assignments.

**Remaining Leave** and **Team Leave** each have independent settings for multiple absence types, workflow statuses and a saved calendar. The starter workflow preselects agreed plans, applications awaiting final approval and posted leave. Status filters affect the next absence, timeline and calendar. HRMS calculates balances by type as of today, December 31 for past years or January 1 for future years.

- **Planned Leave Calendar** opens the native calendar for your own applications or your permitted team. An empty, deleted, inaccessible or incompatible saved calendar opens `default`. Switch the timeline between a year and four weeks. Select a period to open the application.
- **Leave Balances** opens the standard `Employee Leave Balance Summary` report for the company. Personal navigation also sets the employee and balance date. Report and row permissions still apply.

In **Team Leave**, each visible state has its own legend label. Set **Style** on the **Workflow State** record and refresh the widget. Intervals and legend swatches use the background of the corresponding Desk status indicator. In light mode, each interval has a thin outline in the text colour of that indicator. The outline disappears when you switch to dark mode. Periods without a style use a neutral colour.

**Administrator setup**

Check HRMS, Dinext Workflow, the scheduler, employee and approver roles, and each employee's Leave Approver. Review existing workflow priorities, server scripts and draft notifications. Back up any overlapping rules and resolve conflicts before enabling the workflow. Substitute your site's own names in these examples.

To cover all current and future companies, run once

```sh
bench --site localhost execute dinext_portal.portal.leave_setup.configure_site --kwargs '{"planned_types":["Annual Leave"],"notice_days":14}'
```

To configure a single company, use

```sh
bench --site localhost execute dinext_portal.portal.leave_setup.configure --kwargs '{"company":"Example","planned_types":["Annual Leave"],"notice_days":14}'
```

Manage the process in **Workflow**. Use **Activation Condition** and **Selection Order** for company scope and priority. Set document status, role and field updates in **Document States**. Set leave types, date conditions, approver sources, mandatory comments and approval policies in **Transitions**. For the employee's actions, keep the registered candidate source **Leave Applicant**. For the designated manager's actions, select **User Field** and use **Leave Approver**. Assign that user in the Employee record. Changing the assignee there refreshes outstanding decisions.

The starter workflow restricts direct edits to drafts and requests returned for revision. The employee can confirm an agreed plan or use **Revise Leave Dates** to move it to an editable state. **Leave Revision Requested** and **Leave Withdrawn** use **Is Optional State** so those alternatives do not count as pending approvals.

The starter template reads **Days in Advance** from a standard **Notification** for Leave Application. The same interval controls the transition conditions and the reminder before `from_date`. Keep the reference in the transition conditions current if you replace the Notification. If you rename a state, review the notification condition and selected widget statuses. Frappe sends the reminder in the applicant's language. Saving a new interval queues a refresh. The hourly Portal job also asks Dinext Workflow to reevaluate open requests without submitting them.

Configure **Leave Application Statuses** in the shared settings of **Remaining Leave** and **Team Leave**. A personal widget with an empty status selection uses the shared selection. The setup commands initialize the shared defaults for the starter workflow. For a manually configured workflow, choose its states in each widget. The **Approved** filter includes posted HRMS applications that predate planning.

The site template starts with the lowest priority. A company-specific workflow can use a higher priority and its own notice. Check overlapping open requests and notification conditions before enabling a company-specific route. Repeating a starter setup command with the same workflow keeps current settings. Existing workflows are edited in Desk.

On upgrade, Portal carries forward the effective edit restrictions and initializes missing shared widget selections, then removes the old planning settings. It keeps the same workflows, open requests, assignments and decision history. It preserves old Event plans as an archive. Run `bench --site localhost migrate` and keep the scheduler enabled.

### My Company

Open **My Company** in the Desk sidebar for company news, the organization chart and employee events. **Company News** uses **Bento Grid** with size **S** and shows available covers, subtitles and ratings. Pinned articles appear first. **Fit Height to Content** lets the feed grow as you scroll. On a wide screen, the organization chart sits above employee occasions to the right of the feed. Enable **All News** in the widget settings to offer a link to Corporate News.

1. A Workspace Manager can edit the shared dashboard. Add **Navigation Card** widgets for your document library, calendar and support channels. Select or enter a destination that readers can access. In the news widget, leave **Number of Records** blank to load more articles as you scroll. Set a limit to show a fixed number. Select one or more values in **News Categories** and **Publication Kinds** to filter the feed. You can also change the layout.
2. Add **Birthdays**, **Work Anniversaries** or **New Colleagues** from the widget catalog. A System Manager with shared layout edit access can open each widget's settings to enable it, select audience roles and set **Days to Show** from 1 to 366. New instances start disabled with a 30-day period. For birthdays, select a published **Birthday Consent Policy**. A birthday appears when the employee has accepted that policy.
3. Add **Upcoming Company Events** from the My Company catalog and select an Event category. The widget starts with up to six public occurrences within 30 days. Viewers need read access to `Event`. Links appear when they can open `Event` in Desk. Use the same category for a separate calendar shortcut.
4. A System Manager with shared layout edit access can add **New Appointments** from the catalog when HRMS sources are available. Choose **Appointment Sources**, **Appointment Changes**, the period and the record limit. The widget shows effective promotions and transfers that the viewer can read in HRMS.

### Portal data sources

| Workspace | Standard personnel records | Other sources |
| --- | --- | --- |
| My Company | ERPNext `Employee` supplies the reporting hierarchy and dates for birthdays, work anniversaries and new colleagues. `Company`, `Branch`, `Department` and `Designation` supply organization labels. HRMS `Employee Promotion` and `Employee Transfer` supply appointments. | Dinext `Corporate News` and `Corporate News Category` supply publications. Frappe `Event` supplies calendar events. Dinext consent records govern birthday publication. An optional staff directory linked to `Employee` supplies display fields and directory access. |
| My Team | ERPNext `Employee` supplies the team hierarchy. HRMS uses `Leave Application` for approved leave and the decision queue, `Goal` and `Appraisal` for performance, and `Employee Performance Feedback` for the feedback queue. | A configured leave plan can supply planned absences. Frappe `Calendar View` supplies the selected saved calendar. **My Approvals** opens Dinext Workflow approvals. |
| My Cabinet | ERPNext `Employee` supplies the profile. HRMS uses `Salary Slip`, `Leave Application`, `Leave Type`, `Leave Allocation` and `Leave Ledger Entry` for payroll and leave, and `Training Event` and `Training Event Employee` for training. | Frappe Helpdesk `HD Ticket` supplies requests when Helpdesk is installed. Optional service links point to the Workspace chosen in the widget. |

On sites with the optional Staff Records integration enabled, planned absences and training certificates can also use `Event` and `Document` records linked to the standard employee.

### Desk attendance

1. As a System Manager, open **Desk Attendance Settings** from **Corporate Portal → Analytics**. **Tracked Workspaces** starts with the available public **My Company**, **My Team** and **My Cabinet** pages. Select any public Workspace you want to track.
2. Set **Statistics Time Zone** before the first visit and turn on **Collect Workspace Visits**. Collection starts disabled.
3. The **Desk Attendance** and **Workspace Popularity** reports open with a seven-day period and offer standard date filters. Their chart widgets include links to the reports. Set the chart's **Report** field to a permitted saved attendance report to use its saved filters. Use the standard **Dashboard Chart** widget for other chart sources.

### News and Articles

Open **News and Articles** in Desk to manage your own publications as an author,
review your categories as a category owner or see all material as Administrator.
Readers use the **Published Articles** widget on any dashboard. Choose values
in **News Categories** and **Publication Kinds**. Set **Number of Records** to
limit the feed, or leave it blank to load available
publications as the reader scrolls. Pinned items come first, followed by the
most recent available publications. Changing this widget preserves the sidebar.

In the widget settings, turn **Show Cover Image**, **Show Subtitle** and
**Show Ratings** on independently. The rating summary shows the number of
ratings the current user can see and the average on a five-point scale.
Choose **List**, **Equal Cards**, **Masonry**, **Bento Grid** or
**Editorial Grid**. Card sizes **S**, **M** and **L** adjust how many cards fit
across the widget. Bento repeats groups of large and small cards. Editorial
highlights the first publication. Existing widgets start in List with the
optional display fields off. The dashboard loads assets for the layouts it uses.
Click anywhere on the row or card to open the article. Pins and urgency use
icons. The article's optional **Background Color** applies to its row or card.

A System Manager maintains **Publication Kind** and **Corporate News Category**.
A fresh installation with empty catalogs adds these entries once.

| Catalog | Starting entries |
| --- | --- |
| News categories | Company and Strategy, People and Culture, Policies and Processes, Benefits and Support, Learning and Development, Workplace and Services, Company Events |
| Publication kinds | News, Article, Announcement, Instruction |

Starter categories are disabled. Select a user in **Category Owner** and enable
the category when it is ready. The default workflow assigns reviews to that
user. Edit the displayed name to rename an entry while retaining its links.
Desk displays the starter labels in the viewer's language. Add local names and
translations with the standard catalog and **Translation** records. Disabling
an entry removes it from new selections and preserves saved publication links.
Upgrades preserve both catalogs. The publication kind is optional.
In **Publication Settings**, select the active workflow's draft, revision and
review states and the expiry warning interval (seven days by default).
Dashboard layout changes survive upgrades.

**Editorial Plan** shows deadlines, scheduled, current and withdrawn items.
Select a period and group releases by day, week, month, category or kind.
**Publication Analytics** counts eligible comments, ratings and confirmed
Desk openings for the selected period. **Popular Articles** ranks by openings
when collection is enabled and by visible comments otherwise.
**Categories Without Publications** checks overlap with actual publication
intervals. Only category owners and Administrator can check coverage.
Incomplete history is flagged. Approval history, duration, deadline and
delivery links follow their own permissions.

**Record article openings** is off by default. Review data collection and
retention before enabling it. A visible article visit records the signed-in
user and article in View Log. Cached returns count again. Background loads
and comment refreshes do not. View Log retention limits the history available.
Missing collection data does not mean zero readers.

### Corporate News in Desk

When a reader is mentioned in an article discussion, Portal localizes the notification subject for that reader and passes the original comment to Frappe. Email delivery follows the recipient's notification preferences.

The **Dinext Portal** module includes Corporate News, categories, publication
ratings, urgent announcement settings and the delayed delivery queue. To manage
search languages and providers, open **Global Search Settings → Fuzzy Search
Settings**.

Open **Corporate News** in Desk. Submitted articles open in reading mode for every
user who can access them. The title, formatted text and publication date appear
above the comments and rating actions on the original Desk route. The native menu
and workflow actions follow the user's permissions on the article. Sites with
Frappe Comment Xt also show threaded replies, mentions and comment visibility.

The first installation publishes **Getting started with Dinext** in its own
**Getting Started with Dinext** category. Readers with standard news access can
open the article from the news list or a published-articles widget. The article
uses Russian on Russian-language sites and English on other sites. It includes
two packaged images and links to the Dinext guides on `docs.dinext.ru`.
The first setup wizard applies the selected language and time zone to the stock
article. Administrator is the initial category owner. Upgrades retain the
article and category settings.

While editing a draft, add an optional **Subtitle** and attach a **Cover Image**.
The reading view places them above the article body. The private attachment is
available to users who can read the article.

1. Assign **Corporate News Author** and **Corporate News Reader** to the people
   who need them. Set reader access for your audience roles in Role Permission
   Manager. The automatic **Desk User** grant supports scoped editorial access.
2. In **Corporate News Category**, assign the owner in **Category Owner**.
   The stock workflow routes approvals to the assigned Desk user. Administrator
   can send their own drafts through the same workflow. The owner can return
   an article with a reason, approve and submit it, or cancel a submitted
   article to withdraw it. If the owner changes during review, the workflow
   opens a task for the new approver and records the previous task as cancelled.
3. Leave **Company** blank for an article available to eligible readers across
   companies. Choose a company to limit it to readers with permission for that
   company. Set **Publish From**, an optional **Publish Until**, and **Rating
   Visibility** in the draft. A submitted article becomes available when its
   period starts. The end time is exclusive. Leave it empty for a permanent
   article. Updates preserve custom workflows and search settings.
4. For urgent news, select the Corporate News fields and an optional Custom
   System Notification in **Desk Announcement Settings**. Match priority
   against the stored value `Urgent`. If needed, map the urgent audience and
   end date separately from ordinary article access.

**Ratings and reviews** below the article shows the average and recent reviews
the current reader can see. Use **Rate publication** or **Edit review** to save
a rating and optional feedback in a Desk dialog. A public rating is visible to
readers of the article. A private rating is visible to the evaluator, the
article author, the current category owner and Administrator. Comment visibility
is configured per comment.

### Timed Desk announcements

Set the publication window in the source DocType's permissions for both lists
and individual records. Include the start and exclude the end. A blank end
keeps an item published. Limit editorial exceptions to the intended owners.
Check existing shares before enabling timed publications.

In **Desk Announcement Settings**, map the source, headline, urgency, optional
state, publication dates, urgency end, role and company. The banner disappears
at the earlier end. Desk updates open tabs via Realtime and polls every 30 seconds.
To deliver bell alerts, select an enabled **Notification** with event **Custom**,
channel **System Notification** and type **Alert**. Configure its recipients.
The short worker handles immediate delivery after commit. The scheduler checks
**Desk Announcement Delivery** every minute for due and failed items. Delivery
checks access again and stores a receipt per recipient to prevent duplicate alerts.

## Development

Workspaces and DocTypes live in `dinext_portal/dinext_portal`, services in `dinext_portal/portal` and assets in `dinext_portal/public`. Run the following checks on a dedicated test site with the optional applications.

```bash
node --test scripts/test_*.mjs
bench --site test.local run-tests --app dinext_portal --skip-test-records
```

Cypress specs in `cypress/integration` exercise the UI, role checks and Workflow transitions. The module originates in [Dinext Common](https://github.com/Dinext-pro/dinext-common/tree/a01b8fe7d659f5f1514e72b25016fd9915cc4a22/dinext_common). Licensed under [GNU GPL v3](license.txt).
