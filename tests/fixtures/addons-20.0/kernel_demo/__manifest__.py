{
    'name': 'Kernel Demo',
    'summary': 'Custom addon used to prove the extracted distribution can host applications',
    'version': '1.0.0',       # no series prefix: Odoo prefixes its own, so it loads on every series
    'category': 'Hidden',
    'depends': ['base', 'web'],
    'data': [
        'security/kernel_demo_security.xml',
        'security/ir.access.csv',           # Odoo 20: ir.access replaces ir.model.access and ir.rule
        'views/kernel_demo_views.xml',
    ],
    'application': True,
    'author': 'odoo-kernel tests',
    'license': 'LGPL-3',
}
