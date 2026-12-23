from odoo import api, fields, models
from odoo.exceptions import ValidationError


class KernelDemoItem(models.Model):
    _name = 'kernel.demo.item'
    _description = 'Kernel Demo Item'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft', required=True)
    owner_id = fields.Many2one('res.users', default=lambda self: self.env.user, required=True)
    partner_id = fields.Many2one('res.partner')
    quantity = fields.Float()
    double_quantity = fields.Float(compute='_compute_double_quantity', store=True)
    notes = fields.Html()

    @api.depends('quantity')
    def _compute_double_quantity(self):
        for item in self:
            item.double_quantity = item.quantity * 2

    @api.constrains('quantity')
    def _check_quantity(self):
        if any(item.quantity < 0 for item in self):
            raise ValidationError('Quantity must be positive')

    def action_done(self):
        self.write({'state': 'done'})
