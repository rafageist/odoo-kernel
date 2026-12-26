{
    'name': 'Kernel Smoke',
    'summary': 'Real-browser smoke test of the web client on an odoo-kernel distribution',
    'version': '1.0.0',       # no series prefix: Odoo prefixes its own, so it loads on every series
    'category': 'Hidden',
    # HttpCase loads web.assets_tests, whose upstream tours (web, base) need bus and web_tour
    'depends': ['kernel_demo', 'web_tour', 'bus'],
    'author': 'odoo-kernel tests',
    'license': 'LGPL-3',
}
