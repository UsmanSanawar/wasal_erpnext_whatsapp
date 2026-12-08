# WAsal for ERPNext

Send invoices, quotations, orders and other ERPNext documents to your customers on WhatsApp, as a PDF with a message, straight from the document.

WAsal (وصل, "it arrived") is a Frappe app that connects your ERPNext site to the [WAsal service](https://wasal.codexters.io). You link your company's WhatsApp number once by scanning a QR code, and your team can send from ERPNext right away.

> **Get your free API key** from the WAsal service at [wasal.codexters.io](https://wasal.codexters.io): sign up, verify your email, and copy the key from your dashboard.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Setup](#setup)
- [Sending documents](#sending-documents)
- [Notifications and workflows](#notifications-and-workflows)
- [What the app adds to ERPNext](#what-the-app-adds-to-erpnext)
- [Plans and limits](#plans-and-limits)
- [Troubleshooting](#troubleshooting)
- [Coming next](#coming-next)
- [Updating and uninstalling](#updating-and-uninstalling)
- [Development](#development)

## Features

- **Send on WhatsApp** button on Sales Invoice, Quotation, Sales Order, Delivery Note and Payment Entry. Check the number, message and print format, then send.
- **Send automatically**: tick Automatically Send for a document type, and every submitted document goes to the customer in the background.
- **Notifications**: WhatsApp is a channel in standard ERPNext Notifications: on new, save, submit, cancel, value change, or days before or after a date, such as payment reminders.
- **Workflows**: send a message when a document moves to a workflow state, such as Approved.
- **Multiple WhatsApp numbers**: one number for every company, or a separate number for each company. Each document goes out from its own company's number.
- **Connect with a QR code**, the same way as WhatsApp Web. No Meta approval and no message templates needed.
- **Your print formats as PDF**: choose the print format for each document type, and different ones per company, for B2B and B2C (ZATCA) invoices, and for returns. PDFs are made with Google Chrome when the server has it, so Arabic text and modern layouts come out right.
- **Messages you write**: a default message for each document type, in Jinja, like `{{ doc.name }}` or `{{ doc.grand_total }}`, which you can still edit before sending.
- **Customer WhatsApp numbers copied for you**: when the app is installed, each customer's WhatsApp Number is filled from the customer's Mobile No, then its primary contact, then its other contacts, then its primary address, then its other addresses (Saudi mobile numbers). New and edited contacts and addresses fill it too. Numbers someone typed are never overwritten.
- **WhatsApp check**: each customer's number is checked in the background to see whether it is on WhatsApp. This needs a WhatsApp number connected in WAsal Settings.
- **Country picker** on the WhatsApp Number field, with Saudi Arabia selected by default.
- **Delivery status and log**: every message is saved in WAsal Message with its company, sending number and status: sent, delivered, read or failed.
- **Roles and limits**: only users with the WAsal User role (and System Managers) can send. Your plan and usage are shown in WAsal Settings.
- English and Arabic.

## Requirements

- Frappe and ERPNext **v14**, **v15** or **v16**. Each has its own branch: `version-14`, `version-15`, `version-16`.
- A WAsal API key. [Sign up at wasal.codexters.io](https://wasal.codexters.io) to get one for free.
- A WhatsApp number for your business, on a phone that can scan a QR code. A WhatsApp Business number is best.
- Google Chrome on the server, for clear PDFs. The installer offers to install it. Without Chrome, PDFs come from wkhtmltopdf, where Arabic text and some layouts can look broken.
- Background workers running on the bench (they are on any normal production bench). Automatic sends, notifications and number checks run in the background.

## Installation

### Quick install

Run this on the server. It finds your bench, picks the branch for your Frappe version, lists your sites so you can choose where to install, and asks before it changes anything:

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/UsmanSanawar/wasal_erpnext_whatsapp/version-15/install.sh)
```

The same command updates WAsal later. Run it as the user that owns the bench (usually `frappe`); if you run it as root, it switches to that user.

### Step by step

Run these on the server, as the user that owns the bench (usually `frappe`).

1. **Go to your bench.**

   ```sh
   cd ~/frappe-bench
   ```

2. **Get the app.** Use the branch that matches your ERPNext version:

   | ERPNext | Command |
   | --- | --- |
   | v16 | `bench get-app --branch version-16 https://github.com/UsmanSanawar/wasal_erpnext_whatsapp` |
   | v15 | `bench get-app --branch version-15 https://github.com/UsmanSanawar/wasal_erpnext_whatsapp` |
   | v14 | `bench get-app --branch version-14 https://github.com/UsmanSanawar/wasal_erpnext_whatsapp` |

   Not sure which version you have? Run `bench version`.

3. **Install it on your site.** Replace `your-site` with your site name (see `ls sites`):

   ```sh
   bench --site your-site install-app wasal_erpnext
   ```

   This adds the WAsal doctypes, the WhatsApp fields on Customer, the WhatsApp channel in Notifications and the WAsal User role. It also fills each customer's WhatsApp number from their mobile number, contacts or addresses where one is found.

4. **Restart**, so the web workers and background workers load the app:

   ```sh
   bench restart
   ```

   On a production bench managed by supervisor, `sudo supervisorctl restart all` does the same.

5. **Reload the browser** with Ctrl+Shift+R (Cmd+Shift+R on a Mac), then continue with [Setup](#setup).

## Setup

1. **Open WAsal Settings** (search for "WAsal Settings" in the awesome bar) as a System Manager.
2. **Paste your API key** and save. No key yet? [Get your free API key](https://wasal.codexters.io) from the WAsal service. Your plan and this month's usage appear on the page. Once the key is accepted, the field becomes read-only; use **... > Change API Key** to replace it.
3. **Choose how many numbers** under **WhatsApp Numbers**:
   - **One number for all companies**: every company sends from the same number.
   - **Separate number per company**: each company connects its own number. Your plan sets how many numbers you can connect.
4. **Connect WhatsApp.** Click **Connect WhatsApp** (or Connect next to a company). On the phone, open WhatsApp, go to **Settings > Linked devices > Link a device**, and scan the QR code. The status changes to **Connected**.
5. **Set up your documents** in the **Documents** table. A row is already there for Sales Invoice, Quotation, Sales Order, Delivery Note and Payment Entry. For each row you can set:
   - **Default Print Format**: the PDF to send. Empty means the document type's default print format.
   - **Message**: the text sent with the PDF, in Jinja. Leave it empty to send only the PDF.
   - **Automatically Send**: send to the customer as soon as the document is submitted.
   - **Use Print Format Rules**: tick it when the print format depends on the company, on B2B or B2C (ZATCA), or on returns. Ticking it adds Sales Invoice rows for each company to the **Print Format Rules** table (B2B, B2C, B2B Return and B2C Return when the ZATCA app is installed). Each rule has Document Type, Company (empty = all companies), Invoice Type and Print Format; a rule with no print format uses the default.

     A document uses the most specific rule: first rules for its own company, then rules with no company. Within each, a B2C return looks for B2C Return, then Return, then All (a B2B invoice: B2B, then All). Without a matching rule it uses the Default Print Format. B2C comes from the ZATCA app's B2C box on the invoice, or on the customer. Return means Is Return is ticked.

     | Example | Company | Invoice Type | Print Format |
     | --- | --- | --- | --- |
     | One company | (empty) | B2B | Tax Invoice |
     | | (empty) | B2C | Simplified Invoice |
     | | (empty) | Return | Credit Note |
     | Several companies | Company A | B2B | A Tax Invoice |
     | | Company A | B2C | A Simplified Invoice |
     | | Company B | All | B Invoice |
6. **Give the WAsal User role** to the users who should send messages (System Managers can always send).
7. **Check your customers' WhatsApp numbers** (see [Customer](#customer)). They were filled in from the customers' mobile numbers, contacts and addresses during the install, and are checked on WhatsApp once a number is connected.

![WAsal Settings: API Key, WhatsApp Numbers, the WhatsApp status with Connect WhatsApp, and the Documents table](docs/images/wasal-settings.png)

*WAsal Settings. **Sent Messages** at the top opens the list of messages sent.*

The API key works on one ERPNext site. To move to another site or server, click **Move key** on your [WAsal dashboard](https://wasal.codexters.io) first.

## Sending documents

### By hand

1. Open a submitted (or saved) Sales Invoice, Quotation, Sales Order, Delivery Note or Payment Entry.
2. Click **Send on WhatsApp**, next to View at the top of the form.

   ![The Send on WhatsApp button on a Sales Invoice](docs/images/send-on-whatsapp.png)

3. Check the dialog:
   - **From**: the WhatsApp number the message goes out from.
   - **WhatsApp Number**: the customer's number, filled in from the customer. You can change it for this message.
   - **Print Format** and **Message**: filled in from WAsal Settings. You can change them for this message.
4. Click **Send**. The message appears in the **WAsal Message** list, and its status changes to Delivered and Read as the customer receives and opens it.

### Automatically

Tick **Automatically Send** for a document type in WAsal Settings. Every document of that type is sent to its customer when it is submitted, in the background. If the customer has no WhatsApp number, or sending fails, a note is added to the document's timeline.

### Message examples

The message is Jinja, with the document as `doc`:

```jinja
Dear {{ doc.customer_name }},
Please find attached invoice {{ doc.name }} for {{ doc.get_formatted("grand_total") }}, due on {{ frappe.utils.formatdate(doc.due_date) }}.
Thank you.
```

```jinja
Dear {{ doc.party_name }},
We received your payment of {{ doc.get_formatted("paid_amount") }}. Reference: {{ doc.name }}.
```

## Notifications and workflows

WAsal adds **WhatsApp** to the **Channel** list of the standard ERPNext **Notification**. Anything a Notification can do by email, it can now do on WhatsApp.

### Set up a WhatsApp notification

1. Go to **Notification > New** (search "Notification").
2. Set **Channel** to **WhatsApp**.
3. Choose the **Document Type** and **Send Alert On**: New, Save, Submit, Cancel, Value Change, Days Before or Days After.
4. Optionally add a **Condition**, such as `doc.outstanding_amount > 0`.
5. Write the **Message** (Jinja, like the examples above). Tick **Attach Print** to send the document as a PDF, and choose a **Print Format**.
6. **Recipients**:
   - Leave empty to send to the document's customer (their WhatsApp Number).
   - Or add recipients, for example **Receiver By Document Field** set to a mobile number field, or **Receiver By Role** to send to users with that role (their mobile number).
7. Save and keep **Enabled** ticked.

### Workflow example: send when an invoice is approved

1. Create a Notification with **Channel** WhatsApp and **Document Type** Sales Invoice.
2. **Send Alert On**: Value Change. **Value Changed**: `workflow_state`.
3. **Condition**: `doc.workflow_state == "Approved"`.
4. Write the message, tick **Attach Print**, leave Recipients empty, and save.

Each time an invoice moves to Approved, the customer gets the message and PDF on WhatsApp.

### Reminder example: payment due in 3 days

1. **Document Type**: Sales Invoice. **Send Alert On**: Days Before. **Reference Date**: Due Date. **Days Before or After**: 3.
2. **Condition**: `doc.docstatus == 1 and doc.outstanding_amount > 0`.
3. Message: `Dear {{ doc.customer_name }}, invoice {{ doc.name }} of {{ doc.get_formatted("outstanding_amount") }} is due on {{ frappe.utils.formatdate(doc.due_date) }}.`

If a notification cannot be sent (no number, not connected, limit reached), a note is added to the document's timeline instead of an error.

## What the app adds to ERPNext

### WAsal Settings

| Field | What it is |
| --- | --- |
| API Key | Your key from wasal.codexters.io. Stored encrypted. Read-only once accepted; **... > Change API Key** unlocks it. |
| WhatsApp Numbers | One number for all companies, or Separate number per company. |
| WhatsApp | Connection status, the number, Connect and Disconnect, and your plan and usage. |
| Documents | One row per document type: Document Type, Default Print Format, Automatically Send, Message. |
| Use Print Format Rules | Off by default. Ticking it shows the Print Format Rules table and adds Sales Invoice rows for each company. |
| Print Format Rules | Document Type, Company (empty = all), Invoice Type (All, B2B, B2C, Return, B2B Return, B2C Return) and Print Format. The most specific rule wins over the Default Print Format. |

### Customer

A **WhatsApp** section on the Customer form (on the **Address & Contact** tab), also shown in the quick New Customer form. The **WhatsApp > Check WhatsApp** button at the top checks the number again.

![The WhatsApp section on a Customer, with the WhatsApp Number, its check result and the Check WhatsApp button](docs/images/customer-whatsapp.png)

| Field | What it is |
| --- | --- |
| WhatsApp Number | Where WhatsApp messages to this customer go. A phone field with a country picker (Saudi Arabia by default). Filled in for you from the customer's Mobile No, its primary contact, its other contacts, its primary address, then its other addresses: on install, when the customer is saved, and when a contact or address is added or changed. Only Saudi mobile numbers are copied, and a number that is already there is never overwritten. |
| WhatsApp Check | Set in the background after the number changes: On WhatsApp or Not on WhatsApp. Click **WhatsApp > Check WhatsApp** to check again. The check needs a WhatsApp number connected in WAsal Settings; until then it stays empty. |
| WhatsApp Checked On | When the number was last checked. |

### WAsal Message

A log of every message, read-only:

| Field | What it is |
| --- | --- |
| Status | Sent, Delivered, Read or Failed. |
| To, Customer | Who it went to. |
| Company, From Number | Which company and WhatsApp number sent it. |
| Document Type, Document | The ERPNext document it was about. |
| File, Message | The PDF file name and the text. |
| Error | Why it failed, when it did. |
| Sent By | The user who sent it. |

### Role and other changes

- **WAsal User** role: can use Send on WhatsApp and see WAsal Message.
- **Notification > Channel** gets the WhatsApp option. Recipients are optional for WhatsApp.

## Plans and limits

Each API key has a daily and a monthly message limit and a number of WhatsApp numbers it can connect. Your plan and usage are shown in WAsal Settings and on your [WAsal dashboard](https://wasal.codexters.io). When you reach a limit, ERPNext shows a clear message and nothing is sent.

WAsal links your number in the same way as WhatsApp Web. Send only to customers who expect your messages: WhatsApp can block numbers that send spam.

## Troubleshooting

| Message or problem | What to do |
| --- | --- |
| The WAsal API key is not valid | Paste the key again in WAsal Settings, or create a new one on your WAsal dashboard. |
| This API key is already used by another ERPNext site | Each key works on one site. Click **Move key** on your WAsal dashboard, then try again. |
| PDF text or layout looks broken | Install Google Chrome on the server (run the installer again, or `apt install google-chrome-stable`), then restart the bench. |
| WhatsApp is not connected yet | Open WAsal Settings and click Connect WhatsApp, then scan the QR code. |
| Logged out / not connected after it worked before | The phone unlinked the device. Connect again and scan the QR code. |
| This number does not have WhatsApp | Check the customer's number and country code. |
| Message limit is reached | Wait for the next day or month, or contact us to raise your plan. |
| Automatic sends or notifications don't go out | Make sure the bench's background workers are running, and check the document's timeline for a note. |
| The Send on WhatsApp button is missing | The user needs the WAsal User role. Reload the browser after an update. |

## Coming next

- WhatsApp numbers and sending for **Suppliers** (Purchase Order, Purchase Invoice, Payment Entry to suppliers).
- **Employees** (salary slips and HR notifications) and other parties, such as Leads and Contacts.

## Updating and uninstalling

Run the [quick install](#quick-install) command again, or update with bench:

```sh
cd ~/frappe-bench
bench update --apps wasal_erpnext
```

Or, without updating anything else:

```sh
cd ~/frappe-bench/apps/wasal_erpnext && git pull && cd ../..
bench --site your-site migrate
bench restart
```

Uninstall from a site (this removes the WAsal doctypes and their data):

```sh
bench --site your-site uninstall-app wasal_erpnext
bench remove-app wasal_erpnext
```

## Development

Pull requests are welcome. Tests run on a bench with ERPNext:

```sh
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app wasal_erpnext
```

CI runs ruff and the tests on every push.

## License

MIT
