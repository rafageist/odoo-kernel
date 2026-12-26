from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'kernel_demo')
class TestKernelDemo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        group_user = cls.env.ref('kernel_demo.group_kernel_demo_user')
        cls.alice = Users.create({'name': 'Alice', 'login': 'kd_alice', 'group_ids': [(6, 0, group_user.ids)]})
        cls.bob = Users.create({'name': 'Bob', 'login': 'kd_bob', 'group_ids': [(6, 0, group_user.ids)]})
        cls.internal = Users.create({'name': 'Plain', 'login': 'kd_plain',
                                     'group_ids': [(6, 0, cls.env.ref('base.group_user').ids)]})

    def test_compute_and_constraint(self):
        item = self.env['kernel.demo.item'].create({'name': 'x', 'quantity': 2.5})
        self.assertEqual(item.double_quantity, 5.0)
        with self.assertRaises(ValidationError):
            item.quantity = -1

    def test_record_rules(self):
        Item = self.env['kernel.demo.item']
        a = Item.with_user(self.alice).create({'name': 'alice item'})
        b = Item.with_user(self.bob).create({'name': 'bob item'})
        self.assertEqual(Item.with_user(self.alice).search([]), a)
        self.assertEqual(Item.with_user(self.bob).search([]), b)
        with self.assertRaises(AccessError):
            b.with_user(self.alice).read(['name'])
        # admin is manager (granted by data) and sees everything
        self.assertEqual(Item.search([]) & (a | b), a | b)

    def test_acl(self):
        with self.assertRaises(AccessError):
            self.env['kernel.demo.item'].with_user(self.internal).search([])
        item = self.env['kernel.demo.item'].with_user(self.alice).create({'name': 'y'})
        with self.assertRaises(AccessError):
            item.unlink()  # users cannot unlink, managers can
        item.with_user(self.env.ref('base.user_admin')).unlink()

    def test_views_load(self):
        views = self.env['kernel.demo.item'].get_views([(False, 'list'), (False, 'form'), (False, 'search')])
        self.assertEqual(set(views['views']), {'list', 'form', 'search'})
