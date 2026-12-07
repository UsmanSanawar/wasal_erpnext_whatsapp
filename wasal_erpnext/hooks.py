app_name = "wasal_erpnext"
app_title = "WAsal ERPNext"
app_publisher = "Usman Sanawar"
app_description = "Send ERPNext documents and messages to customers on WhatsApp"
app_email = ""
app_license = "MIT"

required_apps = ["frappe/erpnext"]

after_install = "wasal_erpnext.install.after_install"
after_migrate = "wasal_erpnext.install.setup"

doc_events = {
	"Customer": {
		"validate": "wasal_erpnext.customer.validate",
		"on_update": "wasal_erpnext.customer.on_update",
	},
	"Contact": {"on_update": "wasal_erpnext.customer.contact_on_update"},
	"Address": {"on_update": "wasal_erpnext.customer.contact_on_update"},
	"*": {"on_submit": "wasal_erpnext.api.on_submit"},
}

override_doctype_class = {"Notification": "wasal_erpnext.notification.WAsalNotification"}

app_include_js = "/assets/wasal_erpnext/js/wasal.js"
app_include_css = "/assets/wasal_erpnext/css/wasal.css"

SEND_JS = "public/js/send_on_whatsapp.js"
doctype_js = {
	"Customer": "public/js/customer.js",
	"Sales Invoice": SEND_JS,
	"Quotation": SEND_JS,
	"Sales Order": SEND_JS,
	"Delivery Note": SEND_JS,
	"Payment Entry": SEND_JS,
}

scheduler_events = {"hourly": ["wasal_erpnext.api.refresh_recent_statuses"]}

before_tests = "erpnext.setup.utils.before_tests"
