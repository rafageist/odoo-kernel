from odoo.tests import HttpCase, tagged

WAIT = """
const wait = async (sel) => {
    for (let i = 0; i < 300; i++) {
        const el = document.querySelector(sel);
        if (el) { return el; }
        await new Promise((r) => setTimeout(r, 100));
    }
    throw new Error('timeout waiting for ' + sel);
};
"""


@tagged('post_install', '-at_install', 'kernel_browser')
class TestWebClientSmoke(HttpCase):

    def test_web_client_boots(self):
        code = WAIT + """
        (async () => {
            await wait('.o_web_client .o_main_navbar');
            await wait('.o_action_manager .o_action');
            console.log('test successful');
        })().catch((e) => console.error(e.message));
        """
        self.browser_js('/odoo', code, ready='odoo.isReady === true', login='admin', timeout=120)

    def test_custom_list_and_form_views(self):
        code = WAIT + """
        (async () => {
            await wait('.o_list_view');
            (await wait('.o_list_button_add')).click();
            const input = await wait('.o_form_view .o_field_widget[name="name"] input');
            input.value = 'from browser';
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
            await wait('.o_form_view .o_field_widget[name="notes"]');
            await wait('.o_form_view .o_statusbar_status');
            (await wait('.o_form_button_save')).click();
            await wait('.o_form_view .o_form_saved, .o_form_view .o_form_readonly, .o_form_status_indicator_buttons.invisible');
            console.log('test successful');
        })().catch((e) => console.error(e.message));
        """
        self.browser_js('/odoo/action-kernel_demo.kernel_demo_item_action', code,
                        ready='odoo.isReady === true', login='admin', timeout=120)
        self.assertTrue(self.env['kernel.demo.item'].search([('name', '=', 'from browser')]))
