{
    'name': 'Kernel Demo',
    'summary': 'Custom addon used to prove the extracted distribution can host applications',
    'version': '19.0.1.0.0',
    'category': 'Hidden',
    'depends': ['base', 'web'],
    'data': [
        'security/kernel_demo_security.xml',
        'security/ir.model.access.csv',
        'views/kernel_demo_views.xml',
    ],
    'application': True,
    'author': 'odoo-kernel tests',
    'license': 'LGPL-3',
}
