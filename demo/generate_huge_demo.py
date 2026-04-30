import random
from datetime import datetime, timedelta

modalities = [
    ("IRM", "IRM Cérébrale", 2500.0),
    ("SCANNER", "Scanner Thoracique", 1500.0),
    ("ANGIOSCANNER", "Angioscanner Cranien", 3000.0),
    ("COMBIM", "Cone Beam CT maxillo", 1800.0),
    ("ECHOGRAPHIE", "Echographie Pelvienne", 400.0),
    ("ECHODOPPLER", "Echo-Doppler Veineux", 600.0),
    ("MAMMOGRAPHIE", "Mammographie Bilatérale", 800.0),
    ("RADIO", "Radio Pulmonaire", 300.0),
    ("OPACIFICATION", "Urographie IV", 900.0),
    ("RADIO", "Acte Divers", 200.0),
]

xml = "<?xml version='1.0' encoding='utf-8'?>\n<odoo>\n    <data noupdate='1'>\n"

# 1. Departments and Doctors
xml += """
    <!-- HR Departments & Jobs -->
    <record id="demo_department_radiology" model="hr.department">
        <field name="name">Service Radiologie</field>
    </record>
    <record id="demo_job_radiologist" model="hr.job">
        <field name="name">Radiologue</field>
        <field name="department_id" ref="demo_department_radiology" />
    </record>

    <record id="demo_department_gynecology" model="hr.department">
        <field name="name">Service Gynécologie</field>
    </record>
    <record id="demo_job_gynecologist" model="hr.job">
        <field name="name">Gynécologue</field>
        <field name="department_id" ref="demo_department_gynecology" />
    </record>

    <!-- Partners for Employees -->
    <record id="demo_doctor_partner_1" model="res.partner">
        <field name="name">Dr. Nadia Belhaj</field>
    </record>
    <record id="demo_doctor_1" model="hr.employee">
        <field name="name">Dr. Nadia Belhaj</field>
        <field name="work_contact_id" ref="demo_doctor_partner_1" />
        <field name="job_id" ref="demo_job_radiologist" />
        <field name="department_id" ref="demo_department_radiology" />
        <field name="is_radiologue" eval="True" />
    </record>

    <record id="demo_doctor_partner_2" model="res.partner">
        <field name="name">Dr. Sara Al-Rashid</field>
    </record>
    <record id="demo_doctor_2" model="hr.employee">
        <field name="name">Dr. Sara Al-Rashid</field>
        <field name="work_contact_id" ref="demo_doctor_partner_2" />
        <field name="job_id" ref="demo_job_gynecologist" />
        <field name="department_id" ref="demo_department_gynecology" />
        <field name="is_referring_doctor" eval="True" />
    </record>

    <record id="demo_doctor_partner_3" model="res.partner">
        <field name="name">Dr. Amine Tazi</field>
    </record>
    <record id="demo_doctor_3" model="hr.employee">
        <field name="name">Dr. Amine Tazi</field>
        <field name="work_contact_id" ref="demo_doctor_partner_3" />
        <field name="job_id" ref="demo_job_radiologist" />
        <field name="department_id" ref="demo_department_radiology" />
        <field name="is_radiologue" eval="True" />
    </record>

    <record id="demo_doctor_partner_4" model="res.partner">
        <field name="name">Dr. Leila Mansouri</field>
    </record>
    <record id="demo_doctor_4" model="hr.employee">
        <field name="name">Dr. Leila Mansouri</field>
        <field name="work_contact_id" ref="demo_doctor_partner_4" />
        <field name="job_id" ref="demo_job_gynecologist" />
        <field name="department_id" ref="demo_department_gynecology" />
        <field name="is_referring_doctor" eval="True" />
    </record>

    <record id="demo_doctor_partner_5" model="res.partner">
        <field name="name">Dr. Omar Bennani</field>
    </record>
    <record id="demo_doctor_5" model="hr.employee">
        <field name="name">Dr. Omar Bennani</field>
        <field name="work_contact_id" ref="demo_doctor_partner_5" />
        <field name="job_id" ref="demo_job_radiologist" />
        <field name="department_id" ref="demo_department_radiology" />
        <field name="is_radiologue" eval="True" />
    </record>

    <record id="demo_doctor_partner_6" model="res.partner">
        <field name="name">Dr. Fatine Zohra</field>
    </record>
    <record id="demo_doctor_6" model="hr.employee">
        <field name="name">Dr. Fatine Zohra</field>
        <field name="work_contact_id" ref="demo_doctor_partner_6" />
        <field name="job_id" ref="demo_job_gynecologist" />
        <field name="department_id" ref="demo_department_gynecology" />
        <field name="is_referring_doctor" eval="True" />
    </record>
"""

# 2. Products
xml += "\n    <!-- Radiology Demo Products -->\n"
for mod_code, mod_name, price in modalities:
    xml += f"""
    <record id="demo_product_{mod_code.lower()}" model="product.product">
        <field name="name">{mod_name}</field>
        <field name="list_price">{price}</field>
        <field name="type">service</field>
        <field name="is_radiology" eval="True" />
        <field name="radiology_type">examen</field>
        <field name="radiology_modality">{mod_code}</field>
    </record>
"""

# 3. Expenses
expense_types = ['supplies', 'maintenance', 'other']
descriptions = [
    "Achat papier echographie", "Achat gel", "Maintenance Clim IRM",
    "Produits d'entretien", "Frais coursiers", "Fournitures bureau",
    "Reparation porte scanner", "Café et eau", "Produit de contraste"
]

xml += "\n    <!-- Caisse Expenses -->\n"
for i in range(1, 51): # Increased to 50
    days_ago = random.randint(0, 180) # Increased to 6 months
    amount = round(random.uniform(50.0, 2500.0), 2)
    desc = random.choice(descriptions)
    exp_type = random.choice(expense_types)
    state = random.choice(['confirmed', 'confirmed', 'draft'])
    date_str = (datetime.today() - timedelta(days=days_ago)).strftime('%Y-%m-%d')
    xml += f"""    <record id="demo_expense_v2_{i}" model="radiology.cash.expense">
        <field name="description">{desc}</field>
        <field name="amount">{amount}</field>
        <field name="date">{date_str}</field>
        <field name="type">{exp_type}</field>
        <field name="state">{state}</field>
        <field name="responsible_id" ref="base.user_admin" />
    </record>
"""

# 4. Payments
xml += "\n    <!-- Caisse Payments (Inbound/Outbound) -->\n"
pay_ids = []
for i in range(1, 101):
    days_ago = random.choice([0, 0, 0, 1, 2, 7, 14, 30, 60, 120]) # More concentration on today
    ptype = 'inbound' if random.random() > 0.3 else 'outbound'
    part_type = 'customer' if ptype == 'inbound' else 'supplier'
    partner_id = random.choice(['base.res_partner_12', 'base.res_partner_2', 'base.res_partner_3', 'base.res_partner_4'])
    amount = round(random.uniform(100.0, 8000.0), 2)
    journal = random.choice(['bank', 'cash', 'cash'])
    date_str = (datetime.today() - timedelta(days=days_ago)).strftime('%Y-%m-%d')
    pay_id = f"demo_payment_v3_{i}"
    pay_ids.append(pay_id)
    xml += f"""    <record id="{pay_id}" model="account.payment">
        <field name="payment_type">{ptype}</field>
        <field name="partner_type">{part_type}</field>
        <field name="partner_id" ref="{partner_id}" />
        <field name="amount">{amount}</field>
        <field name="date">{date_str}</field>
        <field name="journal_id" model="account.journal" search="[('type', '=', '{journal}')]" />
    </record>
"""

# 5. Invoices
xml += "\n    <!-- Invoices & Commissions -->\n"
inv_ids = []

for i in range(1, 251):  # Increased to 250
    days_ago = random.choice([0, 0, 1, 1, 2, 3, 5, 10, 30, 60, 120]) # More today/yesterday
    mod_code, mod_name, price = random.choice(modalities)
    radiologist_idx = random.choice([1, 3, 5])
    referrer_idx = random.choice([2, 4, 6])
    partner_id = random.choice(['base.res_partner_12', 'base.res_partner_2', 'base.res_partner_3', 'base.res_partner_4'])
    sector = random.choice(['prive', 'mutualiste'])
    qty = random.randint(1, 3)
    
    inv_id = f"demo_invoice_v4_{i}"
    inv_ids.append(inv_id)
    
    date_str = (datetime.today() - timedelta(days=days_ago)).strftime('%Y-%m-%d')
    xml += f"""    <record id="{inv_id}" model="account.move">
        <field name="move_type">out_invoice</field>
        <field name="partner_id" ref="{partner_id}" />
        <field name="radiologist_id" ref="demo_doctor_{radiologist_idx}" />
        <field name="referring_doctor_id" ref="demo_doctor_{referrer_idx}" />
        <field name="patient_sector">{sector}</field>
        <field name="invoice_date">{date_str}</field>
        <field name="date">{date_str}</field>
        <field name="invoice_line_ids"
            eval="[
            (0, 0, {{
                'product_id': ref('demo_product_{mod_code.lower()}'),
                'quantity': {qty},
                'price_unit': {price},
                'name': '{mod_name}',
                'tax_ids': [(5, 0, 0)]
            }})
        ]" />
    </record>
"""

# 6. Post all Invoices & Payments
xml += "\n    <!-- Confirm all invoices & payments using function tag -->\n"
chunk_size = 20
for i in range(0, len(inv_ids), chunk_size):
    chunk = inv_ids[i:i+chunk_size]
    refs = ", ".join([f"ref('{x}')" for x in chunk])
    xml += f"""    <function model="account.move" name="action_post">
        <value eval="[{refs}]" />
    </function>\n"""

for i in range(0, len(pay_ids), chunk_size):
    chunk = pay_ids[i:i+chunk_size]
    refs = ", ".join([f"ref('{x}')" for x in chunk])
    xml += f"""    <function model="account.payment" name="action_post">
        <value eval="[{refs}]" />
    </function>\n"""

xml += "    </data>\n</odoo>"

with open("c:/Users/GrHam/Desktop/Modoock/dev/test/odooapp_radiology_mdck_analytics/demo/radiology_demo_data.xml", "w", encoding="utf-8") as f:
    f.write(xml)
print("Demo data generated successfully.")
