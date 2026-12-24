"""Regenerate the sample PDFs. Development only: pip install reportlab, then
python -m rag_demo.public.make_samples

Every company, product, person and number here is invented.
"""
from pathlib import Path

SAMPLES = {
    "asterline-employee-handbook.pdf": ("Asterline Employee Handbook", [
        [("About this handbook", "This handbook applies to all permanent employees of Asterline, a fictional design and engineering company. It took effect on 1 April 2026. Where a signed employment contract says something different, the contract wins."),
         ("Paid leave", "Every employee gets 22 days of paid leave per calendar year, plus public holidays. Up to 6 unused days carry over into the next year and must be used by 31 March. Days that are not carried over are not paid out, except when an employee leaves the company."),
         ("Sick leave", "Employees get 12 days of paid sick leave per year. A doctor's note is needed only when an absence lasts more than 3 working days in a row. Tell your manager before 10:00 on the first day of absence."),
         ("Parental leave", "Primary caregivers get 26 weeks of paid leave. Secondary caregivers get 4 weeks of paid leave, which can be split into two blocks within the first year after the birth or adoption.")],
        [("Remote work", "Employees may work remotely up to 3 days a week. Tuesday is a shared office day for every team. Working from another country is limited to 20 working days per year and needs approval from the People team at least 3 weeks in advance."),
         ("Working hours", "Core hours are 11:00 to 16:00, Monday to Friday. Outside core hours, employees choose their own schedule. Overtime must be agreed in advance and is returned as time off within 60 days."),
         ("Equipment", "Each employee receives a laptop, which is replaced every 4 years. A lost or stolen laptop must be reported to the IT desk within 2 hours, at any time of day, so that it can be locked remotely."),
         ("Learning budget", "Each employee has a learning budget of 40,000 rupees per year for courses, books and conferences. Any single item above 15,000 rupees needs a manager's approval. The budget does not carry over.")],
        [("Travel and expenses", "Book train or economy class air travel. The hotel limit is 6,500 rupees per night in metro cities and 4,500 rupees elsewhere. Meals are reimbursed up to 1,500 rupees per day. Submit receipts within 14 days of returning; claims after 45 days are not paid."),
         ("Leaving the company", "The notice period is 60 days for permanent employees and 15 days during the six-month probation period. Unused leave is paid out in the final salary. Return all equipment on or before the last working day."),
         ("Raising a concern", "Speak to your manager first, or write to the People team if the concern is about your manager. The People team replies within 5 working days. Nobody may be penalised for raising a concern in good faith.")],
    ]),
    "harbor-home-insurance.pdf": ("Harbor Home Insurance: Policy Summary", [
        [("What this policy is", "This is a summary of a fictional home contents policy from Harbor Insurance. It covers the belongings inside your home, not the building itself. Cover starts at noon on the start date in your schedule and lasts for 12 months."),
         ("What is covered", "Your belongings are covered against fire, lightning, explosion, storm, flood, burst pipes and theft following forced entry. The total limit is 12 lakh rupees. A single item is covered up to 75,000 rupees unless it is listed separately in your schedule."),
         ("Items away from home", "Laptops, phones and cameras are covered away from home anywhere in India, up to 50,000 rupees in total. They are not covered when left unattended in a public place or visible inside a parked vehicle."),
         ("Temporary accommodation", "If your home cannot be lived in after an insured event, the policy pays for similar accommodation for up to 90 days, with a limit of 1.5 lakh rupees.")],
        [("What is not covered", "The policy does not cover wear and tear, damage by pets, gradual damp, cash above 5,000 rupees, or theft without signs of forced entry. It does not cover loss while the home has been empty for more than 45 days in a row, unless you told us beforehand."),
         ("Your excess", "You pay the first 3,000 rupees of every claim. For flood claims, you pay the first 10,000 rupees. No excess applies to temporary accommodation."),
         ("Looking after your home", "Lock all outside doors and accessible windows whenever nobody is at home. Turn off the water supply if the home will be empty for more than 7 days. We may reduce a claim if these steps were not followed.")],
        [("Making a claim", "Report theft to the police within 24 hours and to us within 48 hours. Report all other damage to us within 7 days. Send photographs, receipts where you have them, and the police report number for theft. Do not throw away damaged items until we have confirmed that we do not need to inspect them."),
         ("How claims are paid", "We decide straightforward claims within 10 working days of receiving all documents. Items less than 3 years old are replaced as new. For older items we deduct 10 percent for each year of age, up to 60 percent."),
         ("Cancelling", "You can cancel within 15 days of the start date for a full refund if you have not made a claim. After that, we refund the unused months less a fee of 500 rupees.")],
    ]),
    "brewmate-300-manual.pdf": ("BrewMate 300 Coffee Machine: User Guide", [
        [("Before first use", "The BrewMate 300 is a fictional filter coffee machine. Rinse the water tank and the jug with warm water. Fill the tank to the 1.2 litre line and run two cycles without coffee. Discard that water."),
         ("Making coffee", "Use one level scoop, about 7 grams, of medium ground coffee for each 150 millilitre cup. Close the lid until it clicks, then press Start. A full jug of 8 cups takes about 9 minutes. The hot plate switches itself off after 40 minutes."),
         ("Timer", "Hold the Clock button for 3 seconds to set the time. Press Timer, choose a start time with the plus and minus buttons, and press Start to confirm. The green light stays on while the timer is set.")],
        [("Cleaning", "Wash the jug, lid and filter basket after every use. They are safe on the top rack of a dishwasher. Wipe the body with a damp cloth. Never put the machine itself in water."),
         ("Descaling", "Descale the machine every 60 cycles, or when the orange light blinks. Mix 100 millilitres of white vinegar with 900 millilitres of water, run half a cycle, wait 20 minutes and finish the cycle. Then run two cycles with clean water. Hold Start for 5 seconds to clear the orange light.")],
        [("Error codes", "E1 means that the water tank is empty or not seated properly: refill it and press it down. E2 means that the lid is open. E3 means that the machine has overheated: unplug it, let it cool for 30 minutes and descale it before the next use. E4 means that the heater has failed: stop using the machine and contact support."),
         ("Specifications", "Power: 900 watts at 220 to 240 volts. Capacity: 1.2 litres. Weight: 2.4 kilograms. Cable length: 85 centimetres."),
         ("Warranty", "The machine is covered for 24 months from the date of purchase, and the glass jug for 6 months. The warranty does not cover limescale damage or commercial use. Keep the receipt: support will ask for it, along with the serial number under the base.")],
    ]),
}


def main():
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    navy = HexColor("#17233d")
    title = ParagraphStyle("title", fontName="Times-Bold", fontSize=23, leading=28, textColor=navy, spaceAfter=20)
    heading = ParagraphStyle("heading", fontName="Times-Bold", fontSize=14, leading=18, textColor=navy,
                             spaceBefore=16, spaceAfter=5)
    text = ParagraphStyle("text", fontName="Times-Roman", fontSize=11.5, leading=17)
    folder = Path(__file__).with_name("samples")
    for name, (document_title, pages) in SAMPLES.items():
        def footer(canvas, document, label=document_title):
            canvas.setFont("Times-Italic", 9)
            canvas.drawString(72, 42, f"{label}. Fictional sample document.")
            canvas.drawRightString(A4[0] - 72, 42, f"Page {document.page}")
        story = [Paragraph(document_title, title)]
        for number, sections in enumerate(pages):
            if number:
                story.append(PageBreak())
            for section, body in sections:
                story += [Paragraph(section, heading), Paragraph(body, text)]
        SimpleDocTemplate(str(folder / name), pagesize=A4, leftMargin=72, rightMargin=72, topMargin=72,
                          bottomMargin=72, title=document_title, author="Sample", invariant=1).build(
                              story, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    main()
