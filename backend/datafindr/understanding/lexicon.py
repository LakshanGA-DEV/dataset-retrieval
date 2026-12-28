"""Domain knowledge used by the rule engine.

Topics are hints, not limits: words that match no topic still become search concepts, so any
research area works. Add a topic here to give it synonyms, typical inputs and typical targets.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Topic:
    name: str
    domain: str
    triggers: tuple[str, ...]  # phrases in a title that select the topic
    synonyms: tuple[str, ...] = ()  # equal in meaning, used for search and matching
    related: tuple[str, ...] = ()  # weaker association
    features: tuple[str, ...] = ()
    targets: tuple[str, ...] = ()
    modality: str | None = None
    task: str | None = None
    sensitive: str | None = None
    broad: bool = False  # a kind of task or a wide field, so a more specific topic is the real subject


def T(name: str, domain: str, triggers: str, synonyms: str = "", related: str = "",
      features: str = "", targets: str = "", modality: str | None = None,
      task: str | None = None, sensitive: str | None = None, broad: bool = False) -> Topic:
    def split(value: str) -> tuple[str, ...]:
        return tuple(part.strip() for part in value.split(",") if part.strip())

    return Topic(name, domain, split(triggers), split(synonyms), split(related), split(features),
                 split(targets), modality, task, sensitive, broad)


HEALTH = "Individual health records can be identifying and are often access-controlled."
PEOPLE = "The data describes individuals, so check consent, anonymisation and fairness."
BIOMETRIC = "Faces and voices are biometric data and need an appropriate legal basis."

TOPICS: tuple[Topic, ...] = (
    # Real estate and finance
    T("house prices", "Real estate", "house price, housing price, home price, real estate, property price, house, housing, rent price, apartment price, rental, home value, home values, value of a home, property value, home valuation, property valuation", "housing, house sales, real estate valuation, home values", "property, sale price, median house value", "location, area, rooms, bedrooms, bathrooms, year built, lot size", "price, sale price, median house value", "tabular", "regression"),
    T("stock market", "Finance and economics", "stock price, stock market, stock, share price, equity price, equities, algorithmic trading, quantitative trading, trading model, trading strategy, trading bot, quantitative finance", "stock prices, stock market, ohlc", "trading, nasdaq, s&p 500, financial", "open, high, low, close, volume", "close, return", "time_series", "forecasting"),
    T("credit risk", "Finance and economics", "credit risk, loan default, credit default, loan approval, credit scoring, credit score, loan", "credit, loan default, german credit", "lending, bankruptcy, debt", "income, loan amount, credit history, employment, age", "default, loan status, credit risk", "tabular", "classification", PEOPLE),
    T("credit card fraud", "Finance and economics", "fraud, fraud detection, credit card fraud, fraudulent", "fraudulent transactions, fraud detection, credit card transactions", "anomaly, transactions", "amount, time, merchant, location", "fraud, class", "tabular", "anomaly_detection", PEOPLE),
    T("customer churn", "Business", "churn, customer retention, attrition", "customer churn, attrition", "telecom customers, subscription", "tenure, monthly charges, contract, support calls", "churn", "tabular", "classification", PEOPLE),
    T("customer segmentation", "Business", "customer segmentation, market segmentation, customer behaviour, customer behavior", "customer segmentation, mall customers", "retail customers, purchases", "age, income, spending", "", "tabular", "clustering", PEOPLE),
    T("labour market", "Finance and economics", "labor market, labour market, job market, workforce", "labour market, employment, unemployment", "occupations, wages, jobs", "occupation, region, wage", "", "tabular", None, broad=True),
    T("banknotes", "Finance and economics", "banknote, banknotes, currency note, currency notes, paper money, counterfeit currency, fake currency", "banknotes, currency, counterfeit", "money, authentication", "", "genuine", "image", "classification"),
    T("customer complaints", "Business", "customer complaint, customer complaints, complaint, complaints, customer feedback", "customer complaints, customer feedback", "consumer, reviews, support tickets", "text, product", "category", "text", "classification"),
    T("sales", "Business", "sales, demand forecasting, retail demand, retail, inventory", "store sales, retail sales, demand", "supermarket, promotions, inventory", "store, item, date, promotion, price", "sales, demand", "time_series", "forecasting"),
    T("macroeconomics", "Finance and economics", "gdp, inflation, economic growth, economy, macroeconomic, interest rate, unemployment", "gdp, inflation, macroeconomic, economic indicators", "interest rate, unemployment, consumption, employment", "year, country, gdp, inflation, unemployment", "gdp, inflation", "time_series", "forecasting"),
    T("cryptocurrency", "Finance and economics", "bitcoin, cryptocurrency, crypto, ethereum", "bitcoin, cryptocurrency prices", "blockchain, trading", "open, high, low, close, volume", "close", "time_series", "forecasting"),
    T("insurance", "Finance and economics", "insurance, medical cost, insurance claim, insurance claims", "insurance charges, insurance claims, medical costs", "premium", "age, bmi, smoker, region", "charges, claim", "tabular", "regression", PEOPLE),
    # Education, social, law
    T("enrolment", "Education", "enrollment, enrolment, enrollee, enrollees, future enrollees, student retention, academic risk, at-risk students, higher education", "student enrollment, student retention, higher education", "students, university, dropout", "age, grades, programme", "enrolled", "tabular", "classification", PEOPLE),
    T("student performance", "Education", "student performance, academic performance, student academic performance, student grade, student grades, reading achievement, academic achievement, student achievement, exam score, student success, student dropout, dropout, student", "student performance, academic achievement, student grades, exam scores", "education, school, test scores, dropout", "attendance, study hours, previous grades, parental education, assessments", "final grade, exam score, pass or fail", "tabular", "classification", PEOPLE),
    T("socioeconomic factors", "Social sciences", "socioeconomic, socio-economic, childcare, gender gap, gender pay gap, gender inequality, income inequality, inequality", "socioeconomic indicators, inequality, income", "poverty, employment, households", "income, education, region", "", "tabular", None, broad=True),
    T("armed conflict", "Social sciences", "armed conflict, armed conflicts, conflicts, civil war, political violence, protest, protests, terrorism", "armed conflict, political violence, protests", "events, fatalities, actors", "country, date, actor, fatalities", "", None, None),
    T("crime", "Social sciences", "crime, crime rate, crime prediction, criminal", "crime, crime rates", "police, arrests, homicide, violent crime", "location, date, type", "crime type, crime rate", "tabular", None, PEOPLE),
    T("elections", "Social sciences", "election, voting, voter, vote", "election, voting, votes", "political, survey, president", "age, income, party", "vote", "tabular", None, PEOPLE),
    T("income", "Social sciences", "income prediction, income inequality, census, poverty, wage", "adult census income, census, poverty", "demographics, wages", "age, education, occupation, hours per week", "income", "tabular", "classification", PEOPLE),
    T("population", "Social sciences", "population growth, demographic, demographics, fertility, birth rate", "population, demographics, fertility", "birth rate, migration, census", "country, year, age", "population", "tabular"),
    T("human resources", "Business", "employee attrition, employee, hiring, salary prediction, salary, recruitment, job market, worker productivity", "employee attrition, salary, human resources", "job, recruitment, hr", "age, department, salary, years at company", "attrition, salary", "tabular", None, PEOPLE),
    T("strikes", "Social sciences", "labor strike, labour strike, strikes", "strike duration, labor strikes", "industrial", "", "duration", "tabular"),
    # Health
    T("heart disease", "Healthcare", "heart disease, cardiovascular, cardiac, heart attack, heart failure", "heart disease, cardiovascular disease, heart", "cardiac, cholesterol, blood pressure, transplant", "age, sex, cholesterol, blood pressure, chest pain", "heart disease, target", "tabular", "classification", HEALTH),
    T("diabetes", "Healthcare", "diabetes, diabetic, glucose", "diabetes, diabetic", "glucose, insulin, bmi", "glucose, bmi, age, blood pressure, insulin", "diabetes, outcome, disease progression", "tabular", "classification", HEALTH),
    T("diabetic retinopathy", "Healthcare", "diabetic retinopathy, retinopathy, retinal, fundus", "diabetic retinopathy, retina, fundus images", "eye disease, oct, ultrasound", "", "severity", "image", "classification", HEALTH),
    T("breast cancer", "Healthcare", "breast cancer, mammogram, mammography, breast tumor, breast tumour", "breast cancer, mammography, wisconsin breast cancer", "tumor, malignant, benign, histopathology", "radius, texture, perimeter, area", "diagnosis, malignant", None, "classification", HEALTH),
    T("cancer", "Healthcare", "cancer, tumor, tumour, lung cancer, histopathology, oncology", "cancer, tumor, histopathology", "malignant, metastasis, lymph node, lesion, pathology", "", "diagnosis", None, "classification", HEALTH),
    T("pneumonia", "Healthcare", "pneumonia, chest x-ray, chest xray, x-ray, covid x-ray, lung disease", "pneumonia, chest x-ray", "covid-19, radiograph, lung", "", "diagnosis", "image", "classification", HEALTH),
    T("covid-19", "Healthcare", "covid, covid-19, coronavirus, pandemic, epidemic", "covid-19, coronavirus, sars-cov-2", "epidemic, cases, deaths, vaccination", "date, country, cases, deaths, tests", "cases, deaths", None, None, HEALTH),
    T("malaria", "Healthcare", "malaria, blood cell, blood smear", "malaria, blood smear, blood cells", "parasite, cell images", "", "infected", "image", "classification", HEALTH),
    T("disease", "Healthcare", "disease detection, disease prediction, disease, symptom, diagnosis, medical diagnosis, patient", "disease, medical diagnosis, clinical", "patients, symptoms, health", "age, symptoms, test results", "diagnosis, disease", None, "classification", HEALTH, broad=True),
    T("mental health", "Healthcare", "mental health, depression, stress detection, anxiety, suicide, autism", "mental health, depression, stress", "psychology, emotion", "", "condition", None, "classification", HEALTH),
    T("health records", "Healthcare", "ehr, ehrs, electronic health record, electronic medical record, health record, health records, medical record, medical records, patient record, patient records", "electronic health records, medical records", "hospital, admissions, clinical", "age, diagnosis, medication", "", "tabular", None, HEALTH, broad=True),
    T("medical text", "Healthcare", "clinical notes, clinical text, biomedical text, medical question", "clinical text, biomedical, pubmed", "medical", "", "", "text", None, HEALTH),
    T("genomics", "Biomedical research", "genomics, gene expression, dna, genome, genetic, bacteria", "genomics, dna sequences, gene expression", "bacteria, sequence, bioinformatics", "", "", None, None, HEALTH),
    T("protein structure", "Biomedical research", "protein, protein structure, protein folding", "protein structure, proteins, amino acid", "pdb, casp, folding", "", "structure", None),
    T("drug discovery", "Biomedical research", "drug discovery, molecule, molecular, drug, toxicity, compound", "molecules, drug discovery, bioassay", "chemical, compounds, molecular graph", "", "activity", "graph", "classification"),
    T("hospital readmission", "Healthcare", "hospital readmission, hospital readmissions, readmission, readmissions, icu, intensive care, icu admission, hospital admission, hospital admissions, crisis admission, crisis admissions, emergency department, length of stay", "hospital readmission, hospital admissions, intensive care", "patients, diabetic patients, hospital, discharge", "age, diagnosis, medication, time in hospital", "readmitted", "tabular", "classification", HEALTH),
    T("sleep", "Healthcare", "sleep disorder, sleep disorders, sleep apnea, sleep quality, insomnia, sleep", "sleep, sleep disorder, sleep quality", "health, lifestyle, heart rate", "age, sleep duration, stress level, heart rate", "sleep disorder", "tabular", "classification", HEALTH),
    T("burnout", "Healthcare", "burnout, workplace stress, job stress, employee wellbeing", "burnout, stress, employee mental health", "workload, overtime, survey", "working hours, workload, overtime", "burnout", "tabular", "classification", HEALTH),
    T("healthcare use", "Healthcare", "hospital readmission, healthcare utilization, health expenditure, doctor visits, hospital", "health care, doctor visits, hospital", "insurance, patients, health expenditure", "", "", "tabular", None, HEALTH),
    # Agriculture, environment
    T("crop yield", "Agriculture", "crop yield, crop production, yield prediction, crop, agriculture, farming, wheat, barley, rice", "crop yield, crop production, agricultural yield, crops", "wheat, barley, maize, farm, soil, harvest", "rainfall, temperature, soil type, fertilizer, area, season", "yield, production", "tabular", "regression"),
    T("plant disease", "Agriculture", "plant disease, leaf disease, crop disease, plant leaf, leaf", "plant disease, leaf images, plant leaves", "crop, healthy, diseased, plantvillage, bean", "", "disease class", "image", "classification"),
    T("soil", "Agriculture", "soil, soil quality, fertilizer, irrigation", "soil, fertilizer", "nutrients, ph, irrigation", "nitrogen, phosphorus, potassium, ph", "crop, fertility", "tabular"),
    T("air quality", "Climate and environment", "air quality, air pollution, pm2.5, aqi, pollution", "air quality, air pollution, pm2.5", "emissions, ozone, no2, co2", "pm2.5, pm10, no2, temperature, humidity, wind speed", "aqi, pm2.5", "time_series", "forecasting"),
    T("climate change", "Climate and environment", "climate, climate change, global warming, co2, carbon emission, carbon emissions, greenhouse", "climate change, global temperature, co2 emissions, atmospheric co2", "greenhouse gas, emissions, warming", "year, country, co2, temperature", "temperature, emissions", "time_series", "forecasting"),
    T("weather", "Climate and environment", "weather, rainfall, precipitation, temperature forecasting, storm, wind", "weather, rainfall, precipitation, temperature", "climate, humidity, wind, forecast", "temperature, humidity, pressure, wind speed", "rainfall, temperature", "time_series", "forecasting"),
    T("forest fire", "Climate and environment", "forest fire, wildfire, bushfire", "forest fires, wildfire", "burned area, fire", "temperature, humidity, wind, rain", "burned area", "tabular", "regression"),
    T("flood", "Climate and environment", "flood, flooding, drought, river flow", "flood, river flow, streamflow", "rainfall, water level", "rainfall, river level", "flood", None),
    T("ocean", "Climate and environment", "ocean, sea surface, el nino, sea level", "sea surface temperature, ocean, el nino", "sea", "", "", "time_series"),
    T("water quality", "Climate and environment", "water quality, groundwater, water pollution, potability", "water quality, groundwater", "ph, contamination, potability", "ph, hardness, turbidity", "potability", "tabular", "classification"),
    T("earthquake", "Climate and environment", "earthquake, seismic", "earthquake, seismic", "magnitude", "latitude, longitude, depth", "magnitude", "tabular"),
    T("species", "Climate and environment", "species, biodiversity, wildlife, animal, bird, penguin, flower, insect", "species, biodiversity, wildlife", "animals, birds, plants, habitat", "", "species", None, "classification"),
    T("satellite imagery", "Earth observation", "satellite, satellite image, remote sensing, land cover, land use, aerial", "satellite images, remote sensing, land cover, land use", "sentinel-2, aerial, scene classification", "", "land cover class", "image", "classification"),
    # Energy, transport, engineering
    T("energy consumption", "Energy", "energy consumption, electricity, power consumption, energy demand, load forecasting, energy usage, energy use, energy forecasting, smart grid", "electricity consumption, energy consumption, power load", "smart meter, electric equipment, grid", "timestamp, temperature, household", "consumption, load", "time_series", "forecasting"),
    T("renewable energy", "Energy", "solar, wind power, renewable, photovoltaic", "solar power, wind power, renewable energy", "electricity generation", "irradiance, wind speed", "power output", "time_series", "forecasting"),
    T("building energy", "Energy", "smart building, smart buildings, hvac, building energy", "building energy, hvac, smart buildings", "energy efficiency, heating", "temperature, occupancy", "energy use", "time_series", "regression"),
    T("traffic", "Transportation", "traffic, traffic flow, congestion, accident, road accident, road accidents, traffic accident, transportation", "traffic, road traffic, traffic accidents", "vehicles, travel mode, driving", "time, location, volume", "traffic volume, severity", None, None),
    T("vehicles", "Transportation", "car price, vehicle, car, automobile, fuel efficiency", "cars, vehicles, automobile", "mpg, horsepower, fuel", "mileage, year, engine, brand", "price, mpg", None),
    T("autonomous driving", "Transportation", "autonomous driving, self driving, self-driving, autonomous vehicle, lane detection, road scene", "autonomous driving, driving scenes, road scenes, urban street", "kitti, cityscapes, lidar, pedestrian", "", "", "image", "object_detection"),
    T("flights", "Transportation", "flight delay, airline, aviation, airport, flight, aircraft", "flight delays, airline, airports", "air passengers", "carrier, origin, destination, time", "delay", "tabular"),
    T("turbine damage", "Engineering", "turbine blade, turbine blades, blade damage, gas turbine, gas turbines", "turbine blade damage, surface defects", "inspection, cracks, wear", "", "damage type", "image", "classification"),
    T("smart home", "Engineering", "smart home, smart homes, home automation, smart device, smart devices, household appliance", "smart home, household appliances, home energy", "iot, sensors, appliances", "device, power, time", "", "time_series", broad=True),
    T("protective equipment", "Engineering", "ppe, personal protective equipment, protective equipment, hard hat, hard hats, safety helmet, safety vest", "protective equipment, hard hat, safety helmet", "construction site, workers, safety vest", "", "equipment", "image", "object_detection"),
    T("robot manipulation", "Robotics", "robot, robotic, robotics, manipulation, grasping, robot arm", "robot manipulation, robotic, robot", "grasping, pushing, arm, imitation learning", "", "", None, "reinforcement_learning"),
    T("predictive maintenance", "Engineering", "predictive maintenance, machine failure, remaining useful life, equipment failure, fault detection, bearing", "predictive maintenance, machine failure, fault diagnosis", "sensor, vibration, industrial", "temperature, vibration, pressure", "failure, remaining useful life", "time_series", "classification"),
    T("human activity", "Engineering", "human activity recognition, activity recognition, gesture, wearable, smartwatch, accelerometer", "human activity recognition, gestures, accelerometer, wearable", "smartwatch, sensor, motion", "acceleration, gyroscope", "activity", "time_series", "classification", PEOPLE),
    T("network intrusion", "Cybersecurity", "intrusion, intrusion detection, cyber attack, network attack, network traffic, network security, cybersecurity, botnet, ddos", "network intrusion, intrusion detection, cyber attack", "kdd, malware, network traffic", "duration, protocol, bytes", "attack type", "tabular", "anomaly_detection"),
    T("physics", "Physics", "higgs, particle physics, particle, astronomy, galaxy, star classification", "particle physics, higgs, physics", "collider, simulation, stars", "", "signal", "tabular", "classification"),
    # Common subjects of applied projects
    T("brain tumor", "Healthcare", "brain tumor, brain tumour, glioma", "brain tumor, brain mri, glioma", "neurology, tumor", "", "tumor type", "image", "classification", HEALTH),
    T("skin disease", "Healthcare", "skin lesion, skin cancer, melanoma, skin disease, dermatology, dermatological", "skin lesions, dermatology, melanoma, skin disease", "dermoscopy, rash, eczema", "", "diagnosis", None, "classification", HEALTH),
    T("kidney disease", "Healthcare", "kidney, kidney disease, chronic kidney disease, kidney stone, renal", "kidney disease, renal", "creatinine, dialysis", "age, blood pressure, creatinine", "diagnosis", None, "classification", HEALTH),
    T("liver disease", "Healthcare", "liver, liver disease, hepatitis, cirrhosis", "liver disease, liver disorders, hepatitis", "bilirubin, alcohol", "age, bilirubin, enzymes", "diagnosis", "tabular", "classification", HEALTH),
    T("stroke", "Healthcare", "stroke, brain stroke", "stroke", "hypertension, blood pressure", "age, hypertension, glucose, smoking", "stroke", "tabular", "classification", HEALTH),
    T("neurological disease", "Healthcare", "parkinson, alzheimer, dementia, epilepsy, seizure", "parkinson, alzheimer, dementia, epilepsy", "neurology, cognitive", "", "diagnosis", None, "classification", HEALTH),
    T("physiological signals", "Healthcare", "ecg, eeg, electrocardiogram, arrhythmia, heartbeat, sleep stage, sleep apnea, emg", "ecg, eeg, electrocardiogram, arrhythmia, physiological signals", "heart rate, sensor", "", "condition", "time_series", "classification", HEALTH),
    T("infectious disease", "Healthcare", "dengue, influenza, flu, tuberculosis, outbreak, infectious disease, hiv", "infectious disease, outbreak, epidemic", "cases, transmission", "date, region, cases", "cases", None, None, HEALTH),
    T("obesity", "Healthcare", "obesity, body fat, overweight, bmi", "obesity, body fat, bmi", "weight, height, diet", "age, height, weight, diet", "obesity level", "tabular", None, HEALTH),
    T("maternal health", "Healthcare", "pregnancy, preterm birth, birth weight, maternal, fetal", "pregnancy, birth weight, maternal health", "infant, delivery", "age, blood pressure, weight", "risk", "tabular", "classification", HEALTH),
    T("medical imaging", "Healthcare", "medical image, medical imaging, mri, ct scan, ultrasound, bone fracture, fracture", "medical images, mri, ct scan, x-ray", "radiology, organ", "", "diagnosis", "image", "classification", HEALTH, broad=True),
    T("crop recommendation", "Agriculture", "crop recommendation, crop selection, crop suitability", "crop recommendation, crops, soil nutrients", "nitrogen, phosphorus, rainfall", "nitrogen, phosphorus, potassium, temperature, humidity, ph, rainfall", "crop", "tabular", "classification"),
    T("fruit and vegetables", "Agriculture", "fruit, vegetable, fruit quality", "fruit images, fruits, vegetables", "ripeness, food", "", "type", "image", "classification"),
    T("weeds and pests", "Agriculture", "weed, pest, insect pest, pest detection, weed detection", "weeds, pests, insect", "crop, field", "", "species", "image", "object_detection"),
    T("livestock", "Agriculture", "livestock, cattle, poultry, cow, sheep, chicken, turkey breed", "livestock, cattle, poultry", "farm, animals", "", "breed", None, "classification"),
    T("waste", "Climate and environment", "waste, garbage, trash, recycling, recyclable, litter", "waste, garbage, trash, recycling", "plastic, bin", "", "waste type", "image", "classification"),
    T("land cover", "Climate and environment", "forest cover, cover type, deforestation", "forest cover, covertype, land cover", "trees, vegetation", "elevation, slope, soil type", "cover type", None, "classification"),
    T("landslide", "Climate and environment", "landslide", "landslide", "slope, rainfall", "slope, soil, rainfall", "landslide", None, "classification"),
    T("marine life", "Climate and environment", "marine, underwater, coral, fish species, fish", "marine, underwater, fish", "ocean, sea", "", "species", "image", "classification"),
    T("mushroom", "Climate and environment", "mushroom, fungi", "mushroom, fungi", "edible, poisonous", "cap shape, odor, color", "edible or poisonous", "tabular", "classification"),
    T("water use", "Climate and environment", "water demand, water consumption, water usage", "water consumption, water demand", "household, utility", "date, population", "consumption", "time_series", "forecasting"),
    T("traffic signs", "Transportation", "traffic sign, road sign", "traffic signs, traffic sign recognition", "street, driving", "", "sign", "image", "classification"),
    T("vehicle plates", "Transportation", "license plate, number plate, licence plate", "license plates, number plates", "vehicle, characters", "", "plate", "image", "object_detection"),
    T("road damage", "Transportation", "pothole, road damage, road crack, bridge inspection, pavement", "potholes, road damage, cracks", "road surface", "", "damage type", "image", "object_detection"),
    T("travel and transit", "Transportation", "public transport, bus arrival, taxi, taxi trip, trip duration, bike sharing, ride sharing, transit, metro, train delay", "public transport, taxi trips, bike sharing", "passengers, route, arrival time", "time, distance, location", "duration, demand", "tabular", "regression"),
    T("driver behaviour", "Transportation", "drowsiness, driver drowsiness, distracted driver, driver behaviour, driver behavior, driver fatigue", "driver drowsiness, driver behaviour", "eyes, yawning, face", "", "state", "image", "classification", BIOMETRIC),
    T("malware", "Cybersecurity", "malware, ransomware, malicious software, computer virus", "malware, malicious software", "android, executable", "", "malware family", None, "classification"),
    T("phishing email", "Cybersecurity", "phishing email, phishing emails, phishing mail, phishing message", "phishing email, spam email, phishing", "fraud, email", "text", "phishing", "text", "classification"),
    T("web attacks", "Cybersecurity", "sql injection, cross-site scripting, xss, web attack, web attacks", "sql injection, cross-site scripting, web attack", "malicious query, http requests", "query, payload", "attack", "text", "classification"),
    T("phishing", "Cybersecurity", "phishing, phishing website, phishing websites, malicious url", "phishing, malicious websites", "url, domain", "url length, domain age", "phishing", "tabular", "classification"),
    T("customer value", "Business", "customer lifetime value, customer value, purchase behaviour, purchase behavior, purchase prediction, clickstream", "customer lifetime value, customer purchases, online shoppers", "retail customers, transactions", "purchases, spending, visits", "customer value, purchase", "tabular", None, PEOPLE),
    T("marketing", "Business", "marketing campaign, marketing, advertising, click-through rate, ad click", "marketing campaign, advertising", "customers, conversion", "age, channel, budget", "response", "tabular", "classification"),
    T("supply chain", "Business", "supply chain, backorder, logistics, delivery time, shipment", "supply chain, logistics, orders", "stock, warehouse, delivery", "product, quantity, lead time", "delay, backorder", "tabular", "classification"),
    T("hotels and tourism", "Business", "hotel, hotel booking, tourism, booking cancellation", "hotel bookings, tourism", "reservation, guests", "lead time, stay, price", "cancellation", "tabular", None),
    T("product prices", "Business", "laptop price, mobile price, product price, phone price", "laptop prices, product prices, mobile phone prices", "specifications, brand", "brand, memory, screen size", "price", "tabular", "regression"),
    T("commodity prices", "Finance and economics", "gold price, oil price, commodity price, fuel price, exchange rate", "gold price, oil price, commodity prices, exchange rate", "trading, market", "open, high, low, close", "price", "time_series", "forecasting"),
    T("bankruptcy", "Finance and economics", "bankruptcy, insolvency, financial distress", "bankruptcy, insolvency", "company, financial ratios", "assets, debt, profit", "bankrupt", "tabular", "classification"),
    T("money laundering", "Finance and economics", "money laundering, illicit transactions", "money laundering, illicit transactions", "transactions, fraud, bitcoin", "amount, sender, receiver", "illicit", None, "anomaly_detection"),
    T("banknotes", "Finance and economics", "banknote, counterfeit, fake currency, currency recognition", "banknote, counterfeit currency", "money, notes", "", "genuine", "image", "classification"),
    T("scene text", "Computer vision", "scene text, text detection, text recognition, natural scenes", "scene text, text in images", "ocr, street view", "", "text", "image", "object_detection"),
    T("surface defects", "Engineering", "defect detection, surface defect, manufacturing defect, defect, product inspection", "surface defects, industrial inspection, defects", "steel, manufacturing", "", "defect type", "image", "classification"),
    T("deepfakes", "Computer vision", "deepfake, face forgery, image forgery, manipulated video", "deepfake, face forgery", "fake, manipulated", "", "real or fake", None, "classification", BIOMETRIC),
    T("age and gender", "Computer vision", "age and gender, age estimation, gender classification", "age and gender, gender", "faces, voices", "", "age, gender", None, "classification", BIOMETRIC),
    T("crowds and surveillance", "Computer vision", "crowd, crowd counting, surveillance, pedestrian", "crowd, surveillance, pedestrians", "people, security camera", "", "count", None, None, BIOMETRIC),
    T("sign language", "Computer vision", "sign language, hand gesture, fingerspelling", "sign language, hand gestures", "hands, gesture", "", "sign", "image", "classification"),
    T("environmental sound", "Speech and audio", "environmental sound, sound classification, urban sound, bird sound, bird song, acoustic scene", "environmental sounds, sound events", "noise, recordings", "audio", "sound", "audio", "classification"),
    T("text to speech", "Speech and audio", "text to speech, speech synthesis, voice cloning", "text to speech, speech synthesis", "single speaker, transcript", "text", "audio", "audio"),
    T("language identification", "Natural language processing", "language identification, language detection, spoken language", "language identification, multilingual", "languages", "", "language", None, "classification"),
    T("text emotion", "Natural language processing", "emotion detection from text, emotion from text, emotion in text, sarcasm, sarcasm detection", "emotions, emotion detection, sarcasm", "feelings, tweets", "text", "emotion", "text", "classification"),
    T("named entities", "Natural language processing", "named entity, named entity recognition, entity recognition, information extraction", "named entity recognition, entities", "person, organization, location", "text", "entity", "text", "named_entity_recognition", broad=True),
    T("essays and writing", "Education", "essay, essay scoring, essay grading, plagiarism, grammar", "essays, essay scoring, plagiarism", "students, writing", "text", "score", "text"),
    T("resumes", "Business", "resume, resume screening, curriculum vitae, job description", "resumes, job descriptions", "recruitment, skills", "text", "job category", "text", "classification", PEOPLE),
    T("source code", "Software", "source code, code generation, software defect, bug, code review, programming", "source code, programming, software", "github, functions", "", "", "text"),
    T("materials", "Engineering", "concrete, compressive strength, material strength, steel, alloy", "concrete strength, materials", "cement, mixture", "cement, water, age", "strength", "tabular", "regression"),
    T("batteries", "Energy", "battery, batteries, state of charge", "battery, lithium-ion", "charge, capacity, cycle", "voltage, current, temperature, cycle", "remaining useful life, capacity", "time_series", "regression"),
    T("citation networks", "Research", "citation network, citation networks, citation graph, co-author network", "citation network, citation graph", "academic, authors", "", "topic", "graph", "classification"),
    T("fake accounts", "Social sciences", "bot account, bot accounts, fake account, fake accounts, fake profile, fake profiles, social bot, social bots", "fake accounts, social bots, bot detection", "twitter, instagram, followers", "followers, posts, account age", "bot or human", "tabular", "classification", PEOPLE),
    T("social networks", "Social sciences", "social network, community detection, friendship, influencer", "social network, communities, friendships", "users, graph", "", "community", "graph", None, PEOPLE),
    T("university admission", "Education", "graduate admission, college admission, university admission, admission", "admission, university applicants", "test scores, students", "test scores, grades, research", "chance of admission", "tabular", None, PEOPLE),
    # Language
    T("sentiment", "Natural language processing", "sentiment, sentiment analysis, opinion mining, movie review, movie reviews, product review, product reviews, reviews", "sentiment analysis, sentiment, reviews, opinion", "polarity, ratings, positive, negative, tweets", "text", "sentiment, polarity, rating", "text", "classification"),
    T("social media", "Natural language processing", "twitter, tweet, tweets, social media, reddit", "tweets, twitter, social media, reddit", "posts, comments", "text, user, date", "", "text", broad=True),
    T("language modelling", "Natural language processing", "next-word, next word, word prediction, text prediction, autocomplete, text completion", "language model, text corpus", "wikipedia, books, sentences", "text", "next word", "text", "text_generation"),
    T("meetings and lectures", "Natural language processing", "meeting transcript, lecture transcript, transcripts, meeting summary, meeting notes", "meeting transcripts, dialogue summarization, conversations", "lectures, meetings", "transcript", "summary", "text", "summarization"),
    T("fake news", "Natural language processing", "fake news, misinformation, disinformation, rumor, fact checking", "fake news, misinformation, fact verification", "news, claims, credibility", "text, source", "label", "text", "classification"),
    T("news", "Natural language processing", "news classification, news article, news, headlines, topic classification", "news articles, news", "headlines, journalism, topics", "text", "category", "text"),
    T("spam", "Natural language processing", "spam, spam detection, email spam", "spam, sms spam", "email", "text", "spam", "text", "classification"),
    T("toxic language", "Natural language processing", "hate speech, toxic comment, toxicity detection, offensive language, cyberbullying, abusive", "toxic comments, hate speech, offensive language, toxicity", "comments, moderation, bias", "text", "toxicity", "text", "classification", PEOPLE),
    T("summaries", "Natural language processing", "summarization, summarisation, text summarization, summarizing", "summarization, summaries, abstractive summarization", "articles, documents", "document", "summary", "text", "summarization", broad=True),
    T("translation", "Natural language processing", "translation, machine translation, translate, parallel corpus", "machine translation, parallel corpus, translation", "bilingual, multilingual", "source sentence", "target sentence", "text", "translation", broad=True),
    T("question answering", "Natural language processing", "question answering, reading comprehension, chatbot, conversational, dialogue, virtual assistant", "question answering, reading comprehension, dialogue", "questions, answers, conversation", "question, context", "answer", "text", "question_answering", broad=True),
    T("natural language inference", "Natural language processing", "textual entailment, natural language inference, paraphrase, semantic similarity", "natural language inference, entailment, paraphrase", "sentence pairs", "sentence pair", "label", "text", "classification"),
    T("legal documents", "Law", "legal, law, court, legislation, patent, bill", "legal documents, legislation, patents, bills", "court, congress", "", "", "text"),
    T("scientific papers", "Research", "scientific paper, scientific papers, citation, academic papers, arxiv", "scientific papers, citations, arxiv", "abstracts, pubmed", "", "", "text"),
    T("mathematical reasoning", "Education", "math word problem, math problem, mathematical reasoning, mathematics", "math problems, mathematical reasoning", "algebra, exam", "", "answer", "text", "question_answering"),
    # Vision, audio
    T("face recognition", "Computer vision", "face recognition, facial recognition, face detection, facial, face", "face recognition, faces, face images", "celebrity, facial landmarks, attributes", "", "identity", "image", "classification", BIOMETRIC),
    T("facial emotion", "Computer vision", "facial expression, facial emotion, emotion recognition", "facial expression, emotion recognition", "faces, emotions", "", "emotion", "image", "classification", BIOMETRIC),
    T("handwritten digits", "Computer vision", "handwritten digit, handwritten digits, digit recognition, handwritten number", "handwritten digits, mnist, digits", "handwritten characters, ocr", "", "digit", "image", "classification"),
    T("handwriting", "Computer vision", "handwritten character, handwritten letter, handwritten text, handwriting, handwritten, character recognition, letter recognition, ocr", "handwritten characters, handwriting, handwritten letters, alphabets", "ocr, digits", "", "character", "image", "classification"),
    T("object detection", "Computer vision", "object detection, object recognition, bounding box", "object detection, bounding boxes", "coco, pascal voc, images", "", "bounding boxes", "image", "object_detection", broad=True),
    T("semantic segmentation", "Computer vision", "semantic segmentation, image segmentation, instance segmentation", "segmentation masks, semantic segmentation", "scene parsing, pixel labels", "", "mask", "image", "image_segmentation", broad=True),
    T("depth estimation", "Computer vision", "depth estimation, monocular depth, indoor scene", "depth maps, rgbd, indoor scenes", "kinect, scenes", "", "depth", "image"),
    T("pets", "Computer vision", "dog breed, cat, dog, pet, pets", "dog breeds, cats, pets", "animals", "", "breed", "image", "classification"),
    T("food insecurity", "Social sciences", "food insecurity, food security, hunger, food desert, food deserts", "food insecurity, food security, hunger", "poverty, households, nutrition", "income, household size, region", "food insecurity rate", "tabular", None),
    T("food", "Computer vision", "food recognition, food, recipe, nutrition, calorie", "food images, food", "recipes, dishes, nutrition", "", "food class", None),
    T("wine quality", "Food science", "wine, wine quality", "wine quality, wine", "alcohol, acidity", "acidity, sugar, ph, alcohol", "quality", "tabular", "regression"),
    T("speech recognition", "Speech and audio", "speech recognition, speech to text, transcription, voice recognition, asr", "speech recognition, spoken audio, speech corpus", "librispeech, transcripts, audiobooks", "audio", "transcript", "audio", "speech_recognition"),
    T("speech emotion", "Speech and audio", "speech emotion, voice emotion, emotion from speech", "speech emotion, emotional speech", "audio-visual, actors", "audio", "emotion", "audio", "classification", BIOMETRIC),
    T("speaker", "Speech and audio", "speaker identification, speaker recognition, accent, speaker", "speaker identification, accents", "voice, english accents", "audio", "speaker", "audio", "classification", BIOMETRIC),
    T("music", "Speech and audio", "music, music genre, song, musical, audio classification, instrument", "music, music genre, musical instruments", "audio, notes, drum", "audio", "genre", "audio"),
    T("video understanding", "Computer vision", "video classification, action recognition, video, activity in video", "action recognition, human action videos", "video clips, youtube", "", "action", "video", "classification"),
    T("image captioning", "Computer vision", "image captioning, image caption, visual question answering, vqa", "image captions, visual question answering", "vision language", "", "caption", "multimodal", broad=True),
    # Recommendation, games
    T("movie recommendation", "Recommender systems", "movie recommendation, movie rating, movie ratings, movie", "movie ratings, movielens, movies", "users, items, ratings, reviews", "user, item, timestamp", "rating", "tabular", "recommendation"),
    T("recommendation", "Recommender systems", "recommender system, recommendation system, recommendation engine, recommender, recommendation, collaborative filtering", "recommendation, recommender, user ratings", "users, items, ratings, purchases", "user, item, timestamp", "rating", "tabular", "recommendation", broad=True),
    T("sports", "Sports", "football, cricket, sports, basketball, baseball, soccer, match outcome, player performance, nba, nfl, mlb, nhl, ipl, fifa, world cup, premier league, playoff, playoffs, olympics, marathon, runners, athletes, tennis, hockey, rugby, volleyball", "sports, football, cricket, baseball, basketball", "players, matches, league", "team, player, score", "winner, score", "tabular"),
    T("games", "Games", "game playing, video game, video games, computer game, computer games, atari, chess, starcraft", "games, video games, atari, starcraft", "gameplay, reinforcement learning", "", "", None),
    T("titanic survival", "Social sciences", "titanic, survival prediction", "titanic, passenger survival", "passengers", "age, sex, class, fare", "survived", "tabular", "classification"),
)

DOMAIN_WORDS: dict[str, tuple[str, ...]] = {
    "Healthcare": (
        "medical", "clinical", "hospital", "health", "healthcare", "patients?", "surgery", "disease", "syndrome",
        "disorder", "symptoms?", "blood", "lungs?", "brain", "bones?", "drugs?", "nurs(?:e|ing)", "medicine",
        "diagnosis", "surgical", "dental", "elderly", "fall detection", "therapy", "vaccin\\w+", "virus", "infection", "ambulance",
    ),
    "Cybersecurity": (
        "cyber\\w*", "malicious", "intrusion", "ddos", "botnet", "hack\\w*", "attacks?", "encrypt\\w*", "cryptograph\\w*",
        "authentication", "vulnerabilit(?:y|ies)", "penetration testing", "steganograph\\w*",
    ),
    "Agriculture": ("agricultur\\w*", "farm\\w*", "livestock", "crops?", "harvest", "plants?", "seeds?", "irrigation"),
    "Finance and economics": (
        "finance", "financial", "bank", "banking", "economic", "economics", "market", "investment", "currency",
        "tax", "transactions?",
    ),
    "Business": (
        "customers?", "retail", "business", "marketing", "e-?commerce", "products?", "company", "companies",
        "stores?", "tickets?", "revenue", "workers?", "employees?", "consumers?", "shopping",
    ),
    "Education": (
        "education", "educational", "schools?", "university", "teach\\w*", "learners?", "courses?", "college",
        "exams?", "students?",
    ),
    "Transportation": ("roads?", "transport\\w*", "vehicles?", "drivers?", "bus", "trains?", "railway", "parking", "bicycle"),
    "Climate and environment": (
        "environment", "environmental", "ecology", "ecological", "climate", "forest", "marine", "river", "wildlife",
        "sustainab\\w+", "pollution",
    ),
    "Energy": ("energy", "electric", "electricity", "power", "solar", "battery"),
    "Engineering": ("industrial", "manufacturing", "machines?(?! (?:learning|translation|vision))", "machinery", "equipment", "sensors?", "structural"),
    "Software": ("software", "source code", "programming", "bugs?"),
    "Speech and audio": ("audio", "speech", "voice", "sounds?", "acoustic"),
    "Computer vision": ("images?", "visual", "photos?", "(?<!court )vision", "videos?", "camera", "footage", "cnn", "yolo\\w*"),
    "Natural language processing": (
        "text", "language", "linguistic", "grammar", "spelling", "documents?", "nlp", "articles?", "chat ?bot", "comments?", "tweets?",
    ),
    "Social sciences": ("social", "political", "survey", "society", "poverty", "countries"),
    "Robotics": ("robot", "robotic", "drones?", "uav"),
}

# Names of methods. They say how a project works, so they are neither a subject nor a goal: "logistic
# regression" is a classifier. Some of them do reveal the kind of data or the task.
METHOD_PATTERNS: tuple[tuple[str, str | None, str | None], ...] = (
    (r"\byolo\s?(?:v?\d+\w?)?\b|\bfaster r-?cnn\b|\bbounding box(?:es)?\b", "image", "object_detection"),
    (r"\bu-?net\b|\bmask r-?cnn\b", "image", "image_segmentation"),
    (
        r"\b(?:cnns?|convolutional(?: neural)?(?: networks?)?|resnet\w*|vgg\w*|efficientnet\w*|mobilenet\w*|"
        r"vision transformers?|vit|image processing|opencv)\b",
        "image",
        None,
    ),
    (r"\b(?:s?arimax?|prophet)\b", "time_series", "forecasting"),
    (r"\b(?:bert|roberta|word2vec|tf-?idf|nlp|natural language processing|(?:large )?language models?|llms?)\b", "text", None),
    (r"\b(?:graph neural networks?|gnns?|graph convolutional(?: networks?)?|gcns?)\b", "graph", None),
    (r"\b(?:deep )?(?:rl|q-?learning|q-?networks?)\b|\bdqn\b", None, "reinforcement_learning"),
    (r"\b(?:k-?means|dbscan|hierarchical clustering)\b", None, "clustering"),
    (
        r"\b(?:logistic regression|support vector (?:machines?|regression)|decision trees?|naive bayes|"
        r"gradient boosting|k-?nn|nearest neighbou?rs?|gans?|autoencoders?|genetic algorithms?|flask|django|"
        r"streamlit|iot|blockchain|federated learning|transfer learning|big data)\b",
        None,
        None,
    ),
)

# phrase -> task, in order of priority. These name the task outright.
TASK_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bobject detection\b|\blane detection\b", "object_detection"),
    (r"\brecommend(?:er|ation)(?= (?:systems?|engines?|models?)\b)", "recommendation"),
    (r"(?<!customer )(?<!market )(?<!user )(?<!audience )\bsegmentation\b", "image_segmentation"),
    (
        r"\b(?:customer|market|user|audience) segmentation\b|\bcluster(?:ing)?\b|"
        r"\btopic (?:model(?:l?ing|s)?|extraction|discovery)\b",
        "clustering",
    ),
    (r"\bsummari[sz](?:ation|ing|e|er)\b", "summarization"),
    (r"\bmachine translation\b|\btranslat(?:e|ion|ing|or)\b", "translation"),
    (r"\bquestion[- ]answering\b|\breading comprehension\b|\bchat ?bots?\b|\bvirtual assistant\b", "question_answering"),
    (r"\bnamed[- ]entit(?:y|ies)\b|\bentity recognition\b", "named_entity_recognition"),
    (r"\bspeech recognition\b|\bspeech[- ]to[- ]text\b|\btranscription\b", "speech_recognition"),
    (r"\breinforcement learning\b", "reinforcement_learning"),
    (
        r"\b(?:text|code|story|poem|caption|documentation) generat(?:ion|or)\b|\bparaphrasing\b|\brewriting\b|"
        r"\bcaptioning\b|\b(?:grammar|grammatical|spelling)(?: and \w+)?(?: error)? correction\b",
        "text_generation",
    ),
    (r"\banomal(?:y|ies)\b|\boutlier detection\b|\bintrusion detection\b", "anomaly_detection"),
    (r"\bclassif(?:y|ication|ying|ier)\b|\bsentiment\b|\bdiagnos(?:is|e|ing)\b", "classification"),
    (r"\bforecast(?:ing|s)?\b", "forecasting"),
    (r"\brecommend(?:ation|er|ing)?\b|\bcollaborative filtering\b", "recommendation"),
    (r"\bregression\b", "regression"),
    (r"\btime[- ]series\b", "forecasting"),
)

# What is predicted decides between a number and a class.
QUANTITY = (
    r"\b(?:how (?:much|many|long)|prices?|pricing|costs?|salar(?:y|ies)|wages?|yields?|production|consumption|demand|scores?|temperature|age|"
    r"charges|premiums?|revenue|value|duration|times?|amount|strength|magnitude|emissions?|rates?|popularity|"
    r"productivity|speed|efficiency|rent|expenditure|expectancy|calories|sales|weight|useful life|output|spread|playtimes?|completion times?|scoring)\b"
)
EVENT = (
    r"\b(?:readmissions?|burnout|playoffs?|failures|churn|default|fraud|attrition|dropout|readmission|cancellations?|survival|approval|failures?|"
    r"outcomes?|disease|cancer|diabetes|stroke|attacks?|risk|delays?|success|admission|satisfaction|winners?|"
    r"susceptibility|potability|edibility|eligibility|hotspots?|depression|obesity|birth|side effects?|"
    r"backorders?|judge?ments?|bankruptcy|purchase|type|types|categor(?:y|ies)|class)\b"
)
# Things that have a position in a picture, so "detecting" them usually means drawing a box.
LOCATED = (
    r"\b(?:potholes?|plates?|pests?|weeds?|pedestrians?|vehicles?|helmets?|masks?|weapons?|defects?|cracks?|"
    r"objects?|drones?|ships?|scene text|text(?= (?:detect|locali[sz]|spotting)\w*))\b"
)

MODALITY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(?:videos?(?! ?games?)|footage|surveillance|cctv)\b", "video"),
    (
        r"\b(?:images?|imagery|photos?|photographs?|pictures?|x-?rays?|mri|ct[- ]scans?|scans|radiographs?|"
        r"mammogra\w+|ultrasound|visual|(?<!court )vision|handwrit\w+|camera|microscop\w+|lesions?)\b",
        "image",
    ),
    (r"\b(?:audio|speech|voices?|acoustic|sounds?|spoken|recordings?|songs? recordings?)\b", "audio"),
    (
        r"\b(?:time[- ]series|sensors?|signals?(?! or noise)|hourly|daily readings|e[ce]g|emg|vibration|accelerometer|"
        r"wearables?)\b",
        "time_series",
    ),
    (r"\b(?:geospatial|gis|lidar)\b", "geospatial"),
    (r"\b(?:knowledge graph|social network graph|molecular graph|citation networks?|call graphs?)\b", "graph"),
    (
        r"\b(?:text|tweets?|documents?|articles?|reviews?|comments?|corpus|nlp|essays?|posts?|messages?|"
        r"literature|resumes?|emails?|headlines?|papers)\b",
        "text",
    ),
    (r"\b(?:tabular|structured data|spreadsheet|surveys?|records|questionnaire|census)\b", "tabular"),
)

PLACES: tuple[str, ...] = (
    "india", "tamil nadu", "karnataka", "kerala", "maharashtra", "delhi", "mumbai", "chennai",
    "bangalore", "bengaluru", "hyderabad", "kolkata", "punjab", "gujarat", "united states", "usa",
    "california", "new york", "boston", "texas", "florida", "iowa", "united kingdom", "london",
    "england", "scotland", "europe", "european union", "germany", "france", "spain", "italy",
    "china", "beijing", "japan", "south korea", "indonesia", "pakistan", "bangladesh", "sri lanka",
    "nepal", "africa", "nigeria", "kenya", "ethiopia", "ghana", "south africa", "egypt", "brazil",
    "mexico", "canada", "australia", "singapore", "malaysia", "vietnam", "thailand", "philippines",
    "saudi arabia", "turkey", "iran", "russia", "asia", "latin america", "sub-saharan africa",
    "andhra pradesh", "telangana", "uttar pradesh", "madhya pradesh", "rajasthan", "bihar", "odisha",
    "west bengal", "assam", "haryana", "jharkhand", "chhattisgarh", "goa", "coimbatore", "madurai", "pune",
    "ahmedabad", "jaipur", "peru", "colombia", "argentina", "chile", "ecuador", "portugal", "netherlands",
    "belgium", "switzerland", "austria", "poland", "ukraine", "sweden", "norway", "denmark", "finland",
    "greece", "ireland", "morocco", "uganda", "tanzania", "rwanda", "israel", "iraq", "afghanistan",
    "myanmar", "taiwan", "hong kong", "new zealand", "sao paulo", "chicago", "san francisco",
)

GRANULARITY: tuple[tuple[str, str], ...] = (
    (r"\b(student|patient|customer|person|employee|user|passenger|individual)[- ]?level\b", "per individual"),
    (r"\bhourly\b", "hourly"), (r"\bdaily\b", "daily"), (r"\bweekly\b", "weekly"),
    (r"\bmonthly\b", "monthly"), (r"\b(annual|yearly)\b", "yearly"),
    (r"\b(county|district)[- ]?(level|wise)\b", "per district"),
    (r"\b(country)[- ]?(level|wise)\b", "per country"),
    (r"\bstate[- ]?(level|wise)\b", "per state"),
)
