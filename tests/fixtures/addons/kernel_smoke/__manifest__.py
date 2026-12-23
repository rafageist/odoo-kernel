{
    'name': 'Kernel Smoke',
    'summary': 'Real-browser smoke test of the web client on an odoo-kernel distribution',
    'version': '19.0.1.0.0',
    'category': 'Hidden',
    # HttpCase loads web.assets_tests, whose upstream tours (web, base) need bus and web_tour
    'depends': ['kernel_demo', 'web_tour', 'bus'],
    'author': 'odoo-kernel tests',
    'license': 'LGPL-3',
}
