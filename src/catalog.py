"""Catalog of free and low-cost NYC programs. Retrieval is NOT an eligibility decision.

Each entry says, in plain words, the minimum general requirements ("who"), so
people can judge for themselves without telling the bot private details.
Requirements were paraphrased from each program's official page on the review
date below. Dollar limits and application dates are deliberately left out
because they change; "income limits apply" points people to the official page.

To add a program: add an entry with an official source_url, then run the tests.
"""
import math
import re

REVIEWED_ON = "2026-12-02"
A = "https://access.nyc.gov/programs/"
NYC = "https://www.nyc.gov/site/"


# "today": help you can get the same day (walk in, call, pick up).
# "apply": you apply and wait for a decision or a start date.
SAME_DAY = {"community_food_connection", "homeless_services", "nyc_988", "condoms", "si_ferry",
            "family_justice_centers", "older_adult_centers", "ny_connects", "summerstage"}


def P(id, name, category, description, who, cost, how, source_url, keywords, speed=None, provider=""):
    return dict(id=id, name=name, category=category, description=description, who=who,
                cost=cost, how=how, source_url=source_url, keywords=keywords,
                speed=speed or ("today" if id in SAME_DAY else "apply"), provider=provider)


NONPROFIT = "Nonprofit"

CURATED = [
    # ---------------------------------------------------------------- Food
    P("snap", "SNAP", "Food",
      "Money on an EBT card to buy groceries at stores and farmers markets.",
      "Income limits apply, based mainly on earnings and household size. You can apply regardless of immigration status; some non-citizens qualify.",
      "Free", "Apply online at ACCESS HRA, or call HRA at 718-557-1399.",
      A + "supplemental-nutrition-assistance-program-snap/",
      "food groceries grocery hungry hunger meals snap ebt stamps children family eat"),
    P("community_food_connection", "Community Food Connection (food pantries)", "Food",
      "Free food from food pantries and community kitchens across the city.",
      "No application is described: find a pantry or community kitchen near you and check its hours.",
      "Free", "Use the Food Help NYC map or call 311 to find locations near you.",
      A + "emergency-food-assistance/",
      "food pantry pantries kitchen soup meals hungry hunger groceries emergency eat"),
    P("wic", "WIC", "Food",
      "Monthly healthy food benefits on an eWIC card, plus nutrition counseling and breastfeeding support.",
      "New York State residents who are pregnant, recently pregnant or breastfeeding, or caring for a child under 5. Income limits apply unless enrolled in certain programs. Immigration status not asked.",
      "Free", "Start with WIC's online assistant, or call 800-522-5006 to book an appointment.",
      A + "women-infants-and-children-wic/",
      "baby infant pregnant pregnancy postpartum breastfeeding toddler nutrition wic children formula food"),
    P("summer_ebt", "Summer EBT", "Food",
      "A one-time summer grocery benefit for each school-age child.",
      "Children ages 6 to 16. Automatic for kids on SNAP, Cash Assistance, Medicaid or free school meals; others may apply, and income limits apply.",
      "Free", "Most eligible children get a letter automatically. Helpline: 833-452-0096.",
      A + "summer-ebt/",
      "summer food groceries children kids school ebt"),
    P("school_meals", "Free school meals", "Food",
      "Free breakfast, lunch and after-school meals for NYC public school students.",
      "Students enrolled in NYC public schools.",
      "Free", "Meals are served at school; ask your school about after-school meals.",
      "https://www.schools.nyc.gov/school-life/food/school-meals",
      "school meals lunch breakfast food children kids students"),
    P("csfp", "Commodity Supplemental Food Program (CSFP)", "Food",
      "A free monthly food package with items like dairy, grains, canned meat and produce.",
      "Age 60 or older, living in New York State. Income limits apply. Immigration status is not asked.",
      "Free", "Call a CSFP site near you to apply, then pick up a package each month.",
      A + "commodity-supplemental-food-program-csfp/",
      "food senior seniors older elderly groceries package 60"),
    P("home_delivered_meals", "Home-delivered meals for older adults", "Food",
      "City-funded meals delivered to the homes of older adults who need help to keep living at home.",
      "NYC residents 60 and older who need help staying at home; a case manager visits to confirm.",
      "Usually free; some services may ask for a contribution based on income",
      "Call Aging Connect at 212-244-6469.",
      NYC + "dfta/services/in-home-services.page",
      "meals delivered delivery food senior seniors older elderly homebound home 60 eat eaten alone"),
    P("city_harvest", "City Harvest Mobile Markets and food map", "Food",
      "Free fresh produce at outdoor Mobile Markets, plus a map of free food nearby.",
      "Anyone who needs food. Some sites serve only residents of their borough. No sign-up is described.",
      "Free", "Check the Mobile Market schedule or food map, then walk up during market hours. 646-412-0600.",
      "https://www.cityharvest.org/food-map/",
      "food groceries produce vegetables fruit free hungry pantry fridge market",
      speed="today", provider=NONPROFIT),
    P("food_bank_nyc", "Food Bank For New York City", "Food",
      "Free groceries, hot meals and SNAP help at nearly 800 pantries, soup kitchens and mobile pantries.",
      "Anyone who needs food. Dates and times vary, and food is available while supplies last.",
      "Free", "Use Find Food on the Food Bank's site to search for a pantry near you.",
      "https://www.foodbanknyc.org/get-help/",
      "food groceries pantry pantries soup kitchen hungry meals snap help free",
      speed="today", provider=NONPROFIT),
    P("met_council", "Met Council food pantries", "Food",
      "The country's largest kosher food pantry network, and a growing network of halal pantries.",
      "People who don't have enough food, of any race, faith or background.",
      "Free", "Call 212-453-9500.",
      "https://www.metcouncil.org/services/food/",
      "food kosher halal pantry groceries hungry jewish muslim free",
      speed="today", provider=NONPROFIT),
    P("citymeals", "Citymeals on Wheels", "Food",
      "Home-delivered meals for older New Yorkers who can't shop or cook for themselves.",
      "Age 60 or older, unable to make nutritious meals and with no one to do it, needing some help, "
      "and able to live safely at home with services.",
      "No cost to clients is stated", "Enter your address on Citymeals' site to find your case management agency, "
      "or call 212-687-1234.",
      "https://www.citymeals.org/get-meals",
      "meals food delivered home homebound senior seniors older elderly grandmother grandfather cook shop eat eaten alone",
      provider=NONPROFIT),
    P("glwd", "God's Love We Deliver", "Food",
      "Free home-delivered meals tailored to a medical condition, with no waitlist.",
      "People living with or recovering from a serious illness, such as cancer, Alzheimer's, kidney failure, "
      "COPD or HIV/AIDS, regardless of income.",
      "Free", "Fill in the forms to start meal delivery, or call 212-294-8100.",
      "https://www.glwd.org/get-meals/for-you-or-your-loved-ones/",
      "meals food delivered sick illness cancer hiv aids kidney copd alzheimer medical diet",
      provider=NONPROFIT),
    # ---------------------------------------------------------------- Cash & bills
    P("cash_assistance", "Cash Assistance", "Cash & bills",
      "Monthly cash help that can cover rent, utilities and other basic needs.",
      "Based on income, household size and savings; you prove identity, address and income. Work rules apply if you can work. Apply regardless of immigration status.",
      "Free", "Apply online at ACCESS HRA or at an HRA Benefits Access Center. Infoline: 718-557-1399.",
      A + "cash-assistance/",
      "cash money income bills expenses unemployed unemployment lost job rent utilities family welfare"),
    P("one_shot_deal", "One Shot Deal (Emergency Assistance)", "Cash & bills",
      "Emergency cash for an unexpected crisis, such as back rent, a utility shutoff or lost belongings.",
      "Decided case by case: income, household size, the reason for the need, savings and housing costs are considered.",
      "May need to be repaid", "Apply on ACCESS HRA, then complete an interview. Infoline: 718-557-1399.",
      A + "one-shot-deal/",
      "rent eviction evicted arrears behind housing emergency shutoff overdue lost job bills crisis"),
    P("heap", "HEAP (Home Energy Assistance)", "Cash & bills",
      "Help paying heating and utility bills, paid directly to your provider, plus heating repairs for homeowners.",
      "Renters and homeowners with income under the limits. Repair and tune-up help is for homeowners.",
      "Free", "Apply on ACCESS HRA when the benefit is open, or call 718-557-1399.",
      A + "home-energy-assistance-program-heap/",
      "heat heating energy electricity electric gas utility utilities winter shutoff bills cold"),
    P("cooling_assistance", "Cooling Assistance Benefit", "Cash & bills",
      "Pays for one air conditioner or fan per household, including installation.",
      "Income limits apply, or you receive SNAP, Cash Assistance or certain SSI. Someone in the home must be 60+, under 6, or have a heat-sensitive condition.",
      "Free", "Apply on ACCESS HRA when applications are open; questions: 718-557-1399.",
      A + "cooling-assistance-benefit/",
      "air conditioner ac cooling heat summer hot fan energy utilities"),
    P("free_tax_prep", "NYC Free Tax Prep", "Cash & bills",
      "Free tax filing by IRS-certified volunteers, so you keep refunds and tax credits.",
      "Income limits apply, with higher limits for families with children. Self-employed filers have separate services.",
      "Free", "Find a site on the NYC Free Tax Prep map.",
      NYC + "dca/talk-money/file-your-taxes.page",
      "tax taxes refund credit eitc filing file money income"),
    P("financial_empowerment", "Financial Empowerment Centers", "Cash & bills",
      "Free, confidential one-on-one counseling on budgeting, credit, debt, saving and banking.",
      "Age 18 or older and live or work in NYC. Income and immigration status don't matter.",
      "Free", "Book an appointment online or call 311.",
      NYC + "dca/talk-money/get-free-financial-counseling.page",
      "money debt credit budget bank banking savings financial counseling loans bills"),
    # ---------------------------------------------------------------- Housing
    P("housing_connect", "NYC Housing Connect", "Housing",
      "Apply for affordable apartments and homes to rent or buy through city lotteries.",
      "Income limits apply, based on household size; each lottery sets its own rules. Immigration status does not matter.",
      "Free to apply", "Create a profile on NYC Housing Connect and apply to open lotteries.",
      A + "nyc-housing-connect/",
      "housing apartment affordable rent lottery home buy move"),
    P("right_to_counsel", "Free lawyers for tenants facing eviction", "Housing",
      "Free legal help or a lawyer if you're facing eviction in Housing Court or a NYCHA case.",
      "NYC tenants facing eviction, regardless of immigration status. For other tenant problems, call 311 for the Tenant Helpline.",
      "Free", "Ask for an attorney at your first court date, or call Housing Court Answers at 718-557-1379.",
      NYC + "hra/help/legal-services-for-tenants.page",
      "eviction evicted court lawyer legal tenant landlord rent housing nycha"),
    P("rent_freeze", "Rent Freeze Program (SCRIE / DRIE)", "Housing",
      "Freezes the rent for eligible older adults and people with disabilities.",
      "Older adults (SCRIE) or people with disabilities (DRIE) in eligible apartments. Income limits apply, and you renew it.",
      "Free", "Check eligibility online, then apply through the Department of Finance.",
      NYC + "rentfreeze/index.page",
      "rent freeze increase senior seniors older disability disabled apartment housing"),
    P("homeless_services", "Shelter intake and drop-in centers", "Housing",
      "Apply for shelter, or get meals, showers and case management at drop-in centers.",
      "Anyone experiencing homelessness or a housing crisis. Drop-in centers are open to everyone, regardless of immigration status.",
      "Free", "Go to the intake center for your situation (open 24/7), or call 311.",
      A + "homeless-intake-shelters-and-drop-in-centers-dics/",
      "homeless shelter street sleep sleeping nowhere tonight housing crisis evicted shower drop kicked"),
    P("mitchell_lama", "Mitchell-Lama housing", "Housing",
      "Affordable rentals and co-ops for moderate- and middle-income families, through waiting-list lotteries.",
      "Income limits apply, based on household and apartment size. Apply to each building's list separately.",
      "Application fee per building", "Apply on Mitchell-Lama Connect or by mail.",
      A + "nyc-mitchell-lama/",
      "housing apartment affordable rent coop co-op lottery"),
    P("homefirst", "HomeFirst Down Payment Assistance", "Housing",
      "A forgivable loan toward the down payment or closing costs on your first home.",
      "First-time homebuyers buying a 1-4 family home, condo or co-op in NYC to live in. Income limits apply.",
      "Forgiven if you meet the loan conditions", "Start with an HPD-approved housing counseling agency.",
      A + "homefirst-down-payment-assistance/",
      "buy home house homeowner mortgage down payment first"),
    P("cnycn", "Center for NYC Neighborhoods", "Housing",
      "Free help for homeowners with foreclosure, scams, home repairs and estate planning.",
      "NYC homeowners and homebuyers.",
      "Free", "Call 646-786-0888 or contact the Homeowner Hub online.",
      A + "center-for-nyc-neighborhoods/",
      "homeowner foreclosure mortgage house home repair scam"),
    P("housing_court_answers", "Housing Court Answers hotline", "Housing",
      "Free information about Housing Court and referrals to free lawyers. It does not pay back rent.",
      "Tenants and homeowners in NYC.",
      "Free", "Call (212) 962-4795, Monday to Friday 9 am to 5 pm, or visit an information table at Housing Court.",
      "https://housingcourtanswers.org/contact-us/",
      "eviction evicted court housing court landlord tenant papers notice rent behind repairs",
      speed="today", provider=NONPROFIT),
    P("legal_aid", "The Legal Aid Society", "Housing",
      "Free lawyers for low-income New Yorkers: housing, benefits, immigration, family and more.",
      "Low-income New Yorkers.",
      "Free", "Call 212-577-3300.",
      "https://legalaidnyc.org/get-help/",
      "lawyer legal eviction court benefits denied immigration family law attorney",
      provider=NONPROFIT),
    P("coalition_homeless", "Coalition for the Homeless crisis services", "Housing",
      "Crisis help and eviction prevention for people who are homeless or about to be, plus nightly hot meals.",
      "Homeless New Yorkers and people at risk of losing their home.",
      "Free", "Call the Crisis Intervention Hotline: 1-888-358-2384.",
      "https://www.coalitionforthehomeless.org/",
      "homeless shelter street eviction evicted crisis sleeping nowhere couch meals",
      speed="today", provider=NONPROFIT),
    # ---------------------------------------------------------------- Health
    P("medicaid", "Medicaid", "Health",
      "Free health insurance for doctor visits, hospital stays, mental health, prescriptions, vision and dental.",
      "Live in New York State; meet citizenship or immigration rules; income limits apply. Anyone can get emergency care.",
      "$0 monthly premium; small copays for some services",
      "Apply at NY State of Health or ACCESS HRA, or call 855-355-5777.",
      A + "medicaid/",
      "health insurance uninsured medical doctor medicine hospital disability coverage dental"),
    P("essential_plan", "Essential Plan", "Health",
      "Full health insurance with a $0 monthly premium for adults who don't qualify for Medicaid.",
      "Ages 19 to 64, living in New York State, meeting immigration rules, without Medicaid or job-based coverage. Income limits apply.",
      "$0 monthly premium", "Enroll any time at NY State of Health, or call 855-355-5777.",
      A + "essential-plan/",
      "health insurance uninsured medical doctor coverage adults"),
    P("child_health_plus", "Child Health Plus", "Health",
      "Free or low-cost health insurance with no copays for children.",
      "Children 18 and under in New York State without other insurance, regardless of immigration status. Family income sets the premium.",
      "$0 to a low monthly premium", "Apply through NY State of Health or call 855-355-5777.",
      A + "child-health-plus/",
      "health insurance children kids child doctor coverage medical"),
    P("nyc_care", "NYC Care", "Health",
      "Low-cost primary care and health services at NYC Health + Hospitals for people without insurance.",
      "NYC residents who can't get or afford health insurance. Immigration status is not asked.",
      "Sliding scale from $0; no fees or premiums", "Call 646-692-2273 or visit an NYC Health + Hospitals site.",
      A + "nyc-care/",
      "health doctor uninsured medical hospital clinic care undocumented"),
    P("nyc_988", "NYC 988", "Health",
      "Free, confidential 24/7 mental health and substance use support by phone, text or chat.",
      "Anyone who needs someone to talk to, for themselves or someone they care about.",
      "Free", "Call or text 988. In danger? Call 911.",
      "https://nyc988.cityofnewyork.us/",
      "mental health depression depressed sad anxiety anxious stress stressed crisis suicide talk drugs alcohol substance counseling"),
    P("teenspace", "NYC Teenspace", "Health",
      "Free online therapy with a licensed therapist for teens.",
      "Ages 13 to 17 living in NYC, regardless of school, income or insurance. A parent or guardian consents.",
      "Free", "Sign up online with your address and birthday.",
      NYC + "doh/health/health-topics/teenspace.page",
      "teen teens teenager mental health therapy therapist counseling youth anxiety depression depressed"),
    P("condoms", "NYC Condom Availability Program", "Health",
      "Free condoms and lubricant at businesses, community groups and clinics.",
      "Anyone in the five boroughs.",
      "Free", "Find a location on the NYC Health Map, or call 311.",
      NYC + "doh/health/health-topics/condom.page",
      "condoms sex sexual health safe"),
    P("hasa", "HIV/AIDS Services Administration (HASA)", "Health",
      "A caseworker helps people living with HIV or AIDS get health care and other benefits.",
      "Diagnosed with HIV or AIDS; symptoms are not required.",
      "See the official page", "Call HASA at 718-557-1399.",
      A + "hivaids-services-administration/",
      "hiv aids health"),
    P("medicare_equipment", "Medicare: wheelchairs and scooters", "Health",
      "Medicare Part B helps pay for wheelchairs, power wheelchairs and scooters as medical equipment.",
      "People with Medicare Part B (usually 65 or older, or with a long-term disability) when a doctor sees them "
      "in person and prescribes it as medically necessary.",
      "20% of the approved amount after the Part B deductible",
      "Ask the doctor for a prescription, then use a Medicare-enrolled equipment supplier (search on medicare.gov).",
      "https://www.medicare.gov/coverage/wheelchairs-scooters",
      "wheelchair wheelchairs scooter mobility walk walking walker equipment medicare senior older disability "
      "disabled medical device"),
    P("traid", "NY TRAID assistive technology loans", "Health",
      "Regional TRAID Centers lend assistive devices and show people how to use them at home, school or work.",
      "Any New Yorker with a disability.",
      "No cost listed",
      "Find the Regional TRAID Center for your county on the Justice Center's TRAID page.",
      "https://www.justicecenter.ny.gov/traid-program",
      "wheelchair mobility walker equipment device devices assistive technology loan borrow disability disabled "
      "hearing vision walk walking"),
    P("ny_connects", "NYC NY Connects", "Health",
      "Free information and referrals for long-term care, like home care and caregiver support.",
      "Children and adults of any age, with or without a disability, regardless of income or insurance. Caregivers too.",
      "Free", "Call 311 and ask for NY Connects.",
      A + "nyc-ny-connects/",
      "disability disabled home care caregiver senior older long term care mobility aide"),
    # ---------------------------------------------------------------- Transit
    P("fair_fares", "Fair Fares NYC", "Transit",
      "Half-price subway, bus and Access-A-Ride fares.",
      "NYC residents aged 18 to 64 with income under the limit, regardless of immigration status.",
      "Half-price fares", "Apply online at nyc.gov/fairfares; you'll get an OMNY card by mail.",
      A + "fair-fares/",
      "transport transportation transit subway bus commute train fares metro omny metrocard"),
    P("mta_reduced_fare", "MTA Reduced-Fare", "Transit",
      "Reduced subway, bus and railroad fares for older riders and riders with disabilities.",
      "Age 65 or older, on Medicare for a non-age reason, or with a qualifying disability. Proof of ID and age needed.",
      "Reduced fares", "Apply by mail or at an MTA Customer Service Center.",
      A + "mta-reduced-fare-program/",
      "transit subway bus fares metrocard omny senior seniors older disability disabled"),
    P("access_a_ride", "Access-A-Ride", "Transit",
      "Door-to-door rides, 24/7 in all five boroughs, for people who can't use buses or subways.",
      "People whose disability or health condition keeps them from using buses or subways for some or all trips. "
      "Temporary conditions, like after surgery, can qualify. Immigration status is not asked.",
      "Same fare as a bus or subway ride",
      "Call 877-337-2017 to book an in-person assessment (the ride there is free), then send the mailed application.",
      A + "access-a-ride/",
      "wheelchair mobility walk walking walker cane disability disabled paratransit ride rides transport "
      "transportation doctor appointment senior older bus subway stairs"),
    P("si_ferry", "Staten Island Ferry", "Transit",
      "A free 24/7 ferry between Staten Island and Lower Manhattan.",
      "Anyone. No ticket needed.",
      "Free", "Board at St. George or Whitehall Terminal.",
      "https://www.nyc.gov/html/dot/html/ferrybus/staten-island-ferry.shtml",
      "ferry boat staten island transit fun sightseeing activities"),
    # ---------------------------------------------------------------- Child care & school
    P("three_k", "3-K", "Child care & school",
      "Free, full-day early education for three-year-olds.",
      "NYC families with a child who turns three in the application year. No income test.",
      "Free", "Apply on MySchools, by phone at 718-935-2009, or at a Family Welcome Center.",
      A + "3-k-for-all/",
      "child care childcare preschool 3k toddler school education kids three daycare"),
    P("pre_k", "Pre-K for All", "Child care & school",
      "Free, full-day pre-K for four-year-olds.",
      "NYC families with a child who turns four in the school-start year. No income test.",
      "Free", "Apply on MySchools, by phone at 718-935-2009, or at a Family Welcome Center.",
      A + "pre-k-for-all/",
      "pre-k prek preschool school education kids children four child care childcare"),
    P("head_start", "Head Start / Early Head Start", "Child care & school",
      "Free early education, meals and health screenings for young children.",
      "Families with children 5 and under. Income limits apply; families in shelter or on cash assistance, SNAP or SSI also qualify. No immigration proof needed.",
      "Free", "Find a program with the Head Start Center Locator.",
      A + "head-start/",
      "child care childcare preschool toddler baby infant school education kids daycare"),
    P("child_care_vouchers", "Child Care Vouchers", "Child care & school",
      "Helps pay for licensed child care, or care by relatives or friends.",
      "Children 6 weeks to 13 (19 with a disability) with legal status; parents need not be citizens. Income limits apply, and each parent needs a reason such as work or school.",
      "Small fee for most; free for some families", "Apply on the MyCity app, or call ACS at 212-835-7610.",
      A + "child-care-voucher/",
      "child care childcare daycare babysitter kids children working parent"),
    P("infant_toddler", "Infant and toddler programs", "Child care & school",
      "Free or low-cost year-round care and early education for babies and toddlers.",
      "NYC residents with a child 6 weeks to 5 years with legal status. Income limits apply, plus a reason such as work, school or job search.",
      "Free or low-cost", "Apply on the MyCity app.",
      A + "infant-and-toddler-programs/",
      "child care childcare daycare baby infant toddler kids"),
    P("lyfe", "LYFE (child care for student-parents)", "Child care & school",
      "Free child care for children of student-parents, plus help finishing high school.",
      "Student-parents in an NYC public school or program, with a child 6 weeks to 4 years. Open regardless of immigration status.",
      "Free", "Send the LYFE enrollment packet to a LYFE site.",
      A + "living-for-the-young-family-through-education/",
      "child care childcare teen parent student school high baby"),
    P("child_care_connect", "NYC Child Care Connect", "Child care & school",
      "Search licensed child care programs near you and see their inspection records.",
      "Anyone looking for child care in NYC.",
      "Free to use", "Search on the NYC Child Care Connect website.",
      A + "nyc-child-care-connect/",
      "child care childcare daycare find search kids"),
    P("we_speak_nyc", "We Speak NYC", "Child care & school",
      "Free English conversation classes and materials about city services.",
      "Anyone can join online classes; designed for intermediate English learners 16 and older. No income or immigration test.",
      "Free", "Sign up for an online class or walk into an in-person class.",
      A + "we-speak-nyc/",
      "english esl classes learn language immigrant education adults"),
    # ---------------------------------------------------------------- Work
    P("syep", "Summer Youth Employment Program (SYEP)", "Work",
      "A paid six-week summer job with work-readiness training.",
      "NYC residents aged 14 to 24. Bring photo ID, proof of address and a Social Security card.",
      "Free; you are paid", "Apply online during the application window; call 800-246-4646.",
      A + "summer-youth-employment-program-syep/",
      "job jobs work summer youth teen teens young paid employment"),
    P("workforce1", "Workforce1 Career Centers", "Work",
      "Free job search help, résumé and interview workshops, and training connections.",
      "New Yorkers looking for work. Veterans and their spouses get priority.",
      "Free", "Find a center at nyc.gov/workforce1.",
      NYC + "sbs/careers/careers.page",
      "job jobs work unemployed unemployment career training resume employment lost hire"),
    P("text2work", "Text 2 Work", "Work",
      "Free text alerts for NYC job openings in health care, retail, food service and more.",
      "NYC residents.",
      "Free", "Text NYCJOBS to 91908.",
      A + "text-2-work/",
      "job jobs work alerts text unemployed employment hiring"),
    P("older_adult_employment", "Older Adult Employment Program", "Work",
      "Free training, job search help and paid job placements for older workers.",
      "Age 55 or older, living in NYC, unemployed and looking for work. Income limits apply.",
      "Free", "Apply online or call 212-602-6958.",
      A + "older-adult-employment-program/",
      "job jobs work senior seniors older unemployed training 55"),
    P("paid_family_leave", "NYS Paid Family Leave", "Work",
      "Up to 12 weeks of paid leave to bond with a new child or care for a sick family member.",
      "Work for a New York private employer and have worked long enough there (rules differ for full and part time). Immigration status doesn't matter.",
      "Paid leave", "Tell your employer, then file a claim with its insurance carrier. Helpline: 844-337-6303.",
      A + "nys-paid-family-leave/",
      "leave baby newborn caregiver sick family work job paid parent"),
    P("paid_prenatal_leave", "NYS Paid Prenatal Leave", "Work",
      "Up to 20 paid hours a year for pregnancy-related medical appointments.",
      "Private-sector and nonprofit employees. Government employees are not covered.",
      "Paid at your normal rate", "Tell your employer you're taking it.",
      A + "nys-paid-prenatal-leave/",
      "pregnant pregnancy prenatal doctor leave work job paid"),
    # ---------------------------------------------------------------- Legal, ID & family
    P("idnyc", "IDNYC", "Legal, ID & family",
      "A free city photo ID you can use for city services and libraries.",
      "Anyone living in NYC aged 10 or older, regardless of immigration status, record or housing.",
      "Free", "Apply in person at an enrollment center; bring documents.",
      A + "idnyc/",
      "id identification card idnyc immigrant undocumented documents"),
    P("immigration_legal", "Free immigration legal help (MOIA)", "Legal, ID & family",
      "Free legal screenings and help with citizenship, green cards, DACA and TPS.",
      "Immigrants regardless of documentation status. Some providers have income limits.",
      "Free", "Call the MOIA hotline at 1-800-354-0365, or 311.",
      A + "moia-immigration-legal-support-centers/",
      "immigration immigrant lawyer legal citizenship green card daca tps undocumented asylum"),
    P("family_justice_centers", "Family Justice Centers", "Legal, ID & family",
      "Free, confidential help for survivors: safety planning, counseling and legal advocacy.",
      "Survivors of intimate partner violence, sex trafficking or elder abuse, regardless of income or immigration status.",
      "Free", "Walk into any center on weekdays, 9 to 5, or call 1-800-621-HOPE.",
      NYC + "ocdv/get-help/get-help.page",
      "domestic violence abuse abused partner safety survivor trafficking unsafe"),
    P("child_support", "Child Support Services", "Legal, ID & family",
      "Help setting up and collecting child support.",
      "A parent or guardian who is the main caregiver of a child under 21. Immigration status is not asked.",
      "No fee stated", "Apply online at childsupport.ny.gov, by mail, or through Family Court.",
      A + "child-support-enforcement/",
      "child support parent kids children custody father mother"),
    P("older_adult_centers", "Older Adult Centers", "Legal, ID & family",
      "Free meals, fitness, classes and activities at 300+ centers.",
      "New Yorkers aged 60 and older.",
      "Free", "Find a center on NYC Aging's site or call 212-244-6469.",
      NYC + "dfta/services/older-adult-center.page",
      "senior seniors older elderly center activities meals friends 60 lonely"),
    P("safe_horizon", "Safe Horizon 24-hour hotline", "Legal, ID & family",
      "Crisis counseling, safety planning and help finding shelter, 24/7, in more than 25 languages.",
      "Anyone who has experienced domestic or partner violence, crime, abuse or sexual assault. Confidential.",
      "Free", "Call 1-800-621-4673 any time, or use chat on Safe Horizon's site.",
      "https://www.safehorizon.org/hotline",
      "domestic violence abuse abusive partner husband boyfriend assault crime victim unsafe scared shelter",
      speed="today", provider=NONPROFIT),
    P("liveon_benefits", "LiveOn NY benefits help for older adults", "Legal, ID & family",
      "Free help for older New Yorkers to apply for and renew SNAP, SCRIE/DRIE, HEAP, Medicare Savings and Lifeline.",
      "Older New Yorkers, plus their families and caregivers.",
      "Free", "Call 212-398-5045 or fill in the confidential screener on LiveOn NY's site.",
      "https://www.liveon-ny.org/benefits-outreach",
      "senior seniors older elderly retired benefits apply application help renew medicare grandmother grandfather",
      speed="today", provider=NONPROFIT),
    # ---------------------------------------------------------------- Free things to do
    # Library facts come from the city's guide to library cards (DYCD, Library_Card_doc_final.pdf)
    # and Brooklyn Public Library's own pages. None of the three systems charge late fines.
    P("brooklyn_library", "Brooklyn Public Library card", "Free things to do",
      "A free library card for books, eBooks, museum passes and more at Brooklyn's 61 libraries.",
      "Anyone who lives, works, owns property or goes to school in New York State. One card per person. "
      "Teens 13 and older can apply without a parent.",
      "Free", "Sign up online at bklynlibrary.org/card. For a full-access card, bring ID to a branch.",
      "https://www.bklynlibrary.org/card",
      "library libraries books ebooks read reading borrow brooklyn"),
    P("nypl_card", "New York Public Library card", "Free things to do",
      "A free library card for books, eBooks and more at NYPL's 92 libraries in Manhattan, the Bronx and Staten Island.",
      "Anyone can apply. Teens 13 to 17 can apply without a parent and without ID. "
      "A digital card is available from age 13 without ID.",
      "Free", "Apply online at nypl.org/librarycard. For a full-access card, bring ID to a branch.",
      "https://www.nypl.org/librarycard",
      "library libraries books ebooks read reading borrow manhattan bronx staten island"),
    P("queens_library_card", "Queens Public Library card", "Free things to do",
      "A free library card for books, eBooks and more at Queens' 65 libraries.",
      "Adults and teens need photo ID and proof of address. Teens 12 and older can apply without a parent.",
      "Free", "Register online at queenslibrary.org, then bring photo ID and proof of address to a branch.",
      "https://www.queenslibrary.org/index.php/get-a-card",
      "library libraries books ebooks read reading borrow queens"),
    P("bpl_technology", "Free computers and Wi-Fi at Brooklyn libraries", "Work",
      "Public computers at every open Brooklyn branch, free Wi-Fi, laptops to borrow at some branches, "
      "and one-on-one tech help from Digital Navigators in several languages.",
      "Brooklyn Public Library cardholders. Laptop borrowing is for ages 13 and older.",
      "Free (printing costs 10 cents black and white, 50 cents color)",
      "Bring your library card to any open branch. Computer sessions are 30 minutes.",
      "https://www.bklynlibrary.org/use-the-library/tech",
      "computer computers internet wifi online laptop print printing printer email tech digital brooklyn"),
    P("bpl_adult_learning", "Brooklyn Public Library adult learning", "Work",
      "Free classes for adults: English for speakers of other languages (ESOL), basic education, "
      "and preparation for the high school equivalency (HSE/GED) exam.",
      "Adults in Brooklyn.",
      "Free", "Call 718-622-4460 extension 5, or email HSE@bklynlibrary.org.",
      "https://www.bklynlibrary.org/adult-learning",
      "english esol ged hse diploma class classes literacy reading writing learn adult brooklyn"),
    P("bpl_business_career", "Brooklyn Public Library Business & Career Center", "Work",
      "Help finding a job and starting or running a small business, plus laptop loans, "
      "on the second floor of the Central Library at Grand Army Plaza.",
      "Anyone.",
      "Free", "Visit the Central Library or call 718-968-7275.",
      "https://www.bklynlibrary.org/business",
      "job jobs work resume career business small entrepreneur brooklyn"),
    P("culture_pass", "Culture Pass", "Free things to do",
      "Free passes to 100+ NYC museums, gardens and cultural places with your library card.",
      "Library cardholders 13 and older from the Brooklyn, Queens or New York public libraries.",
      "Free", "Log in with your library card at culturepass.nyc and reserve a date.",
      "https://www.culturepass.nyc/",
      "museum museums culture art garden zoo fun family activities events library"),
    P("summerstage", "SummerStage", "Free things to do",
      "Free outdoor concerts and shows in Central Park and neighborhood parks in summer.",
      "Anyone. Some benefit concerts are ticketed.",
      "Free (most shows)", "Check the SummerStage calendar for dates.",
      "https://cityparksfoundation.org/summerstage/",
      "concerts music shows events park parks summer fun dance"),
]


def _city_programs():
    """Programs imported from NYC's official benefits dataset (scripts/import_city_programs.py)."""
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "data" / "city_programs.json"
    if not path.exists():
        return []
    return json.loads(path.read_text())["programs"]


PROGRAMS = CURATED + _city_programs()


def public_program(program):
    return {key: value for key, value in program.items() if key not in ("keywords", "updated", "text")} | {
        "reviewed_on": program.get("updated") or REVIEWED_ON, "status": "Worth exploring",
        "basis": "Topic match only; eligibility has not been assessed.",
    }


def _stem(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


# Everyday words mapped onto catalog keywords.
SYNONYMS = {
    "grandfather": "older", "grandmother": "older", "grandpa": "older", "grandma": "older",
    "grandparent": "older", "elderly": "older", "aging": "older", "retired": "older",
    "handicapped": "disabled", "disability": "disabled", "paralyzed": "disabled", "injured": "disabled",
    "wheelchair": "mobility", "walker": "mobility", "cane": "mobility", "scooter": "mobility",
    "starving": "hungry", "groceries": "food", "evicted": "eviction", "landlord": "rent",
}
# Words that say nothing about which program fits.
FILLER = {"help", "need", "needs", "free", "get", "find", "want", "apply", "program", "programs", "nyc", "new",
          "york", "city", "people", "please", "can", "anyone", "someone", "thing", "things", "really", "just",
          "pay", "paying", "paid", "afford", "cant", "cannot"}
_KEYWORDS = [{_stem(k): k for k in program["keywords"].split()} for program in PROGRAMS]
BY_ID = {program["id"]: program for program in PROGRAMS}
_ORDER = {program["id"]: i for i, program in enumerate(PROGRAMS)}
_DOC_FREQ = {}
for _words in _KEYWORDS:
    for _w in _words:
        _DOC_FREQ[_w] = _DOC_FREQ.get(_w, 0) + 1


def _weight(word):
    """Inverse document frequency: a word in 2 programs says more than one in 10."""
    return math.log(1 + len(PROGRAMS) / _DOC_FREQ[word])


def keyword_scores(query: str) -> dict:
    """{program id: weighted keyword score}; rarer words count more."""
    words = {_stem(w) for w in re.findall(r"[a-z0-9]+", query.lower())} - FILLER
    words |= {_stem(SYNONYMS[w]) for w in words if w in SYNONYMS}
    return {program["id"]: sum(_weight(w) for w in words & set(keywords))
            for program, keywords in zip(PROGRAMS, _KEYWORDS) if words & set(keywords)}


# Programs that only make sense if the person said something specific.
HOMEOWNER = {"own", "owns", "owner", "homeowner", "homeowners", "property", "mortgage", "house", "foreclosure",
             "buy", "buying", "co", "op"}
REQUIRES = {pid: HOMEOWNER for pid in (
    "city_senior_citizen_homeowners_exemption_sche", "city_disabled_homeowners_exemption_dhe",
    "city_school_tax_relief_program_star", "city_veterans_exemption", "city_national_flood_insurance_program",
    "cnycn", "homefirst")}


def _allowed(program, words):
    need = REQUIRES.get(program["id"])
    return need is None or bool(need & words)


_NO_MODEL = object()
_model_cache = {"model": None}


def need_model():
    """The trained need-matching model (scripts/train_needs.py), or None."""
    if _model_cache["model"] is None:
        try:
            from .ml.needs import NeedModel, MODEL_PATH
            _model_cache["model"] = NeedModel.load(MODEL_PATH) if MODEL_PATH.exists() else _NO_MODEL
        except Exception:
            _model_cache["model"] = _NO_MODEL
    model = _model_cache["model"]
    return None if model is _NO_MODEL else model


AGE = re.compile(r"\b(?:i'?m|i am|he'?s|she'?s|he is|she is|is|aged?|turning|turned)\s+(\d{1,3})\b", re.I)


def with_age_words(query: str) -> str:
    """'I'm 68' -> adds 'senior older'; '15' -> 'teen youth'. Ages say a lot about which programs fit."""
    extra = []
    for match in AGE.finditer(query):
        age = int(match[1])
        if 60 <= age <= 110:
            extra.append("senior")
        elif 13 <= age <= 19:
            extra.append("teen")
    return query + (" " + " ".join(extra) if extra else "")


def search_programs(query: str, limit: int = 8, model="default") -> list[dict]:
    """Programs related to what the person said. Uses the need-matching model when
    one has been trained, else weighted keywords. model=None forces keywords."""
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        raise ValueError("query must contain 1–1000 characters")
    model = need_model() if model == "default" else model
    query = with_age_words(query)
    scores = keyword_scores(query)
    if model is not None:
        ranked = model.rank(query, PROGRAMS, scores)
    else:
        ranked = sorted(((score, BY_ID[pid]) for pid, score in scores.items()),
                        key=lambda pair: (-pair[0], _ORDER[pair[1]["id"]]))
    said = set(re.findall(r"[a-z0-9]+", query.lower()))
    ranked = [(score, program) for score, program in ranked if _allowed(program, said)]
    if not ranked:
        return []
    # Drop weak side matches: keep programs at least 40% as relevant as the best,
    # but don't cut a reasonable runner-up just because one program dominates.
    best = ranked[0][0]
    results = []
    for score, program in ranked:
        strong = score >= 0.4 * best
        runner_up = len(results) < 4 and score >= 0.2 * best
        if not (strong or runner_up) or len(results) == limit:
            break
        item = public_program(program)
        words = sorted(w for w in program["keywords"].split()
                       if _stem(w) in {_stem(x) for x in re.findall(r"[a-z0-9]+", query.lower())})
        item["basis"] = ("Related to your request" + (": " + ", ".join(words[:6]) if words else "")
                         + ". Eligibility is not yet assessed.")
        results.append(item)
    return results
