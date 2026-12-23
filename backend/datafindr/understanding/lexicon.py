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


def T(name: str, domain: str, triggers: str, synonyms: str = "", related: str = "",
      features: str = "", targets: str = "", modality: str | None = None,
      task: str | None = None, sensitive: str | None = None) -> Topic:
    def split(value: str) -> tuple[str, ...]:
        return tuple(part.strip() for part in value.split(",") if part.strip())

    return Topic(name, domain, split(triggers), split(synonyms), split(related), split(features),
                 split(targets), modality, task, sensitive)


HEALTH = "Individual health records can be identifying and are often access-controlled."
PEOPLE = "The data describes individuals, so check consent, anonymisation and fairness."
BIOMETRIC = "Faces and voices are biometric data and need an appropriate legal basis."

TOPICS: tuple[Topic, ...] = (
    # Real estate and finance
    T("house prices", "Real estate", "house price, housing price, home price, real estate, property price, house, housing, rent price, apartment price, rental", "housing, house sales, real estate valuation, home values", "property, sale price, median house value", "location, area, rooms, bedrooms, bathrooms, year built, lot size", "price, sale price, median house value", "tabular", "regression"),
    T("stock market", "Finance and economics", "stock price, stock market, stock, share price, equity price, equities", "stock prices, stock market, ohlc", "trading, nasdaq, s&p 500, financial", "open, high, low, close, volume", "close, return", "time_series", "forecasting"),
    T("credit risk", "Finance and economics", "credit risk, loan default, credit default, loan approval, credit scoring, credit score, loan", "credit, loan default, german credit", "lending, bankruptcy, debt", "income, loan amount, credit history, employment, age", "default, loan status, credit risk", "tabular", "classification", PEOPLE),
    T("credit card fraud", "Finance and economics", "fraud, fraud detection, credit card fraud, fraudulent", "fraudulent transactions, fraud detection, credit card transactions", "anomaly, transactions", "amount, time, merchant, location", "fraud, class", "tabular", "anomaly_detection", PEOPLE),
    T("customer churn", "Business", "churn, customer retention, attrition", "customer churn, attrition", "telecom customers, subscription", "tenure, monthly charges, contract, support calls", "churn", "tabular", "classification", PEOPLE),
    T("customer segmentation", "Business", "customer segmentation, market segmentation, customer behaviour, customer behavior", "customer segmentation, mall customers", "retail customers, purchases", "age, income, spending", "", "tabular", "clustering", PEOPLE),
    T("sales", "Business", "sales, demand forecasting, retail demand, retail, inventory", "store sales, retail sales, demand", "supermarket, promotions, inventory", "store, item, date, promotion, price", "sales, demand", "time_series", "forecasting"),
    T("macroeconomics", "Finance and economics", "gdp, inflation, economic growth, economy, macroeconomic, interest rate, unemployment", "gdp, inflation, macroeconomic, economic indicators", "interest rate, unemployment, consumption, employment", "year, country, gdp, inflation, unemployment", "gdp, inflation", "time_series", "forecasting"),
    T("cryptocurrency", "Finance and economics", "bitcoin, cryptocurrency, crypto, ethereum", "bitcoin, cryptocurrency prices", "blockchain, trading", "open, high, low, close, volume", "close", "time_series", "forecasting"),
    T("insurance", "Finance and economics", "insurance, medical cost, insurance claim, insurance claims", "insurance charges, insurance claims, medical costs", "premium", "age, bmi, smoker, region", "charges, claim", "tabular", "regression", PEOPLE),
    # Education, social, law
    T("student performance", "Education", "student performance, academic performance, student academic performance, student grade, student grades, exam score, student success, student dropout, dropout, student", "student performance, academic achievement, student grades, exam scores", "education, school, test scores, dropout", "attendance, study hours, previous grades, parental education, assessments", "final grade, exam score, pass or fail", "tabular", "classification", PEOPLE),
    T("crime", "Social sciences", "crime, crime rate, crime prediction, criminal", "crime, crime rates", "police, arrests, homicide, violent crime", "location, date, type", "crime type, crime rate", "tabular", None, PEOPLE),
    T("elections", "Social sciences", "election, voting, voter, vote", "election, voting, votes", "political, survey, president", "age, income, party", "vote", "tabular", None, PEOPLE),
    T("income", "Social sciences", "income prediction, income inequality, census, poverty, wage", "adult census income, census, poverty", "demographics, wages", "age, education, occupation, hours per week", "income", "tabular", "classification", PEOPLE),
    T("population", "Social sciences", "population growth, demographic, demographics, fertility, birth rate", "population, demographics, fertility", "birth rate, migration, census", "country, year, age", "population", "tabular"),
    T("human resources", "Business", "employee attrition, employee, hiring, salary prediction, salary, resume", "employee attrition, salary, human resources", "job, recruitment, hr", "age, department, salary, years at company", "attrition, salary", "tabular", None, PEOPLE),
    T("strikes", "Social sciences", "labor strike, labour strike, strikes", "strike duration, labor strikes", "industrial", "", "duration", "tabular"),
    # Health
    T("heart disease", "Healthcare", "heart disease, cardiovascular, cardiac, heart attack, heart failure", "heart disease, cardiovascular disease, heart", "cardiac, cholesterol, blood pressure, transplant", "age, sex, cholesterol, blood pressure, chest pain", "heart disease, target", "tabular", "classification", HEALTH),
    T("diabetes", "Healthcare", "diabetes, diabetic, glucose", "diabetes, diabetic", "glucose, insulin, bmi", "glucose, bmi, age, blood pressure, insulin", "diabetes, outcome, disease progression", "tabular", "classification", HEALTH),
    T("diabetic retinopathy", "Healthcare", "diabetic retinopathy, retinopathy, retinal, fundus", "diabetic retinopathy, retina, fundus images", "eye disease, oct, ultrasound", "", "severity", "image", "classification", HEALTH),
    T("breast cancer", "Healthcare", "breast cancer, mammogram, mammography, breast tumor, breast tumour", "breast cancer, mammography, wisconsin breast cancer", "tumor, malignant, benign, histopathology", "radius, texture, perimeter, area", "diagnosis, malignant", None, "classification", HEALTH),
    T("cancer", "Healthcare", "cancer, tumor, tumour, lung cancer, skin cancer, melanoma, histopathology, oncology", "cancer, tumor, histopathology", "malignant, metastasis, lymph node, lesion, pathology", "", "diagnosis", None, "classification", HEALTH),
    T("pneumonia", "Healthcare", "pneumonia, chest x-ray, chest xray, x-ray, covid x-ray, lung disease", "pneumonia, chest x-ray", "covid-19, radiograph, lung", "", "diagnosis", "image", "classification", HEALTH),
    T("covid-19", "Healthcare", "covid, covid-19, coronavirus, pandemic, epidemic", "covid-19, coronavirus, sars-cov-2", "epidemic, cases, deaths, vaccination", "date, country, cases, deaths, tests", "cases, deaths", None, None, HEALTH),
    T("malaria", "Healthcare", "malaria, blood cell, blood smear", "malaria, blood smear, blood cells", "parasite, cell images", "", "infected", "image", "classification", HEALTH),
    T("disease", "Healthcare", "disease detection, disease prediction, disease, symptom, diagnosis, medical diagnosis, patient", "disease, medical diagnosis, clinical", "patients, symptoms, health", "age, symptoms, test results", "diagnosis, disease", None, "classification", HEALTH),
    T("mental health", "Healthcare", "mental health, depression, stress detection, anxiety, suicide", "mental health, depression, stress", "psychology, emotion", "", "condition", None, "classification", HEALTH),
    T("medical text", "Healthcare", "clinical notes, clinical text, biomedical text, medical question", "clinical text, biomedical, pubmed", "medical", "", "", "text", None, HEALTH),
    T("genomics", "Biomedical research", "genomics, gene expression, dna, genome, genetic, bacteria", "genomics, dna sequences, gene expression", "bacteria, sequence, bioinformatics", "", "", None, None, HEALTH),
    T("protein structure", "Biomedical research", "protein, protein structure, protein folding", "protein structure, proteins, amino acid", "pdb, casp, folding", "", "structure", None),
    T("drug discovery", "Biomedical research", "drug discovery, molecule, molecular, drug, toxicity, compound", "molecules, drug discovery, bioassay", "chemical, compounds, molecular graph", "", "activity", "graph", "classification"),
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
    T("traffic", "Transportation", "traffic, traffic flow, congestion, accident, road accident, transportation", "traffic, road traffic, traffic accidents", "vehicles, travel mode, driving", "time, location, volume", "traffic volume, severity", None, None),
    T("vehicles", "Transportation", "car price, vehicle, car, automobile, fuel efficiency", "cars, vehicles, automobile", "mpg, horsepower, fuel", "mileage, year, engine, brand", "price, mpg", None),
    T("autonomous driving", "Robotics", "autonomous driving, self driving, self-driving, autonomous vehicle, lane detection, road scene", "autonomous driving, driving scenes, road scenes, urban street", "kitti, cityscapes, lidar, pedestrian", "", "", "image", "object_detection"),
    T("flights", "Transportation", "flight delay, airline, aviation, airport, flight", "flight delays, airline, airports", "air passengers", "carrier, origin, destination, time", "delay", "tabular"),
    T("robot manipulation", "Robotics", "robot, robotic, robotics, manipulation, grasping, robot arm", "robot manipulation, robotic, robot", "grasping, pushing, arm, imitation learning", "", "", None, "reinforcement_learning"),
    T("predictive maintenance", "Engineering", "predictive maintenance, machine failure, remaining useful life, equipment failure, fault detection, bearing", "predictive maintenance, machine failure, fault diagnosis", "sensor, vibration, industrial", "temperature, vibration, pressure", "failure, remaining useful life", "time_series", "classification"),
    T("human activity", "Engineering", "human activity recognition, activity recognition, gesture, wearable, smartwatch, accelerometer", "human activity recognition, gestures, accelerometer, wearable", "smartwatch, sensor, motion", "acceleration, gyroscope", "activity", "time_series", "classification", PEOPLE),
    T("network intrusion", "Cybersecurity", "intrusion, intrusion detection, cyber attack, network attack, malware, network security, cybersecurity", "network intrusion, intrusion detection, cyber attack", "kdd, malware, network traffic", "duration, protocol, bytes", "attack type", "tabular", "anomaly_detection"),
    T("physics", "Physics", "higgs, particle physics, particle, astronomy, galaxy, star classification", "particle physics, higgs, physics", "collider, simulation, stars", "", "signal", "tabular", "classification"),
    # Language
    T("sentiment", "Natural language processing", "sentiment, sentiment analysis, opinion mining, movie review, movie reviews, product review, product reviews, reviews", "sentiment analysis, sentiment, reviews, opinion", "polarity, ratings, positive, negative, tweets", "text", "sentiment, polarity, rating", "text", "classification"),
    T("social media", "Natural language processing", "twitter, tweet, tweets, social media, reddit", "tweets, twitter, social media, reddit", "posts, comments", "text, user, date", "", "text"),
    T("fake news", "Natural language processing", "fake news, misinformation, disinformation, rumor, fact checking", "fake news, misinformation, fact verification", "news, claims, credibility", "text, source", "label", "text", "classification"),
    T("news", "Natural language processing", "news classification, news article, news, headlines, topic classification", "news articles, news", "headlines, journalism, topics", "text", "category", "text"),
    T("spam", "Natural language processing", "spam, spam detection, phishing", "spam, sms spam, phishing", "email", "text", "spam", "text", "classification"),
    T("toxic language", "Natural language processing", "hate speech, toxic comment, toxicity detection, offensive language, cyberbullying, abusive", "toxic comments, hate speech, offensive language, toxicity", "comments, moderation, bias", "text", "toxicity", "text", "classification", PEOPLE),
    T("summaries", "Natural language processing", "summarization, summarisation, text summarization, summarizing", "summarization, summaries, abstractive summarization", "articles, documents", "document", "summary", "text", "summarization"),
    T("translation", "Natural language processing", "translation, machine translation, translate, parallel corpus", "machine translation, parallel corpus, translation", "bilingual, multilingual", "source sentence", "target sentence", "text", "translation"),
    T("question answering", "Natural language processing", "question answering, reading comprehension, chatbot, conversational, dialogue, virtual assistant", "question answering, reading comprehension, dialogue", "questions, answers, conversation", "question, context", "answer", "text", "question_answering"),
    T("natural language inference", "Natural language processing", "textual entailment, natural language inference, paraphrase, semantic similarity", "natural language inference, entailment, paraphrase", "sentence pairs", "sentence pair", "label", "text", "classification"),
    T("legal documents", "Law", "legal, law, court, legislation, patent, bill", "legal documents, legislation, patents, bills", "court, congress", "", "", "text"),
    T("scientific papers", "Research", "scientific paper, scientific papers, citation, academic papers, arxiv", "scientific papers, citations, arxiv", "abstracts, pubmed", "", "", "text"),
    T("mathematical reasoning", "Education", "math word problem, math problem, mathematical reasoning, mathematics", "math problems, mathematical reasoning", "algebra, exam", "", "answer", "text", "question_answering"),
    # Vision, audio
    T("face recognition", "Computer vision", "face recognition, facial recognition, face detection, facial, face", "face recognition, faces, face images", "celebrity, facial landmarks, attributes", "", "identity", "image", "classification", BIOMETRIC),
    T("facial emotion", "Computer vision", "facial expression, facial emotion, emotion recognition", "facial expression, emotion recognition", "faces, emotions", "", "emotion", None, "classification", BIOMETRIC),
    T("handwritten digits", "Computer vision", "handwritten digit, handwriting, digit recognition, ocr, character recognition", "handwritten digits, handwritten characters, digits", "ocr, mnist", "", "digit", "image", "classification"),
    T("object detection", "Computer vision", "object detection, object recognition, bounding box", "object detection, bounding boxes", "coco, pascal voc, images", "", "bounding boxes", "image", "object_detection"),
    T("semantic segmentation", "Computer vision", "semantic segmentation, image segmentation, instance segmentation", "segmentation masks, semantic segmentation", "scene parsing, pixel labels", "", "mask", "image", "image_segmentation"),
    T("depth estimation", "Computer vision", "depth estimation, monocular depth, indoor scene", "depth maps, rgbd, indoor scenes", "kinect, scenes", "", "depth", "image"),
    T("pets", "Computer vision", "dog breed, cat, dog, pet, pets", "dog breeds, cats, pets", "animals", "", "breed", "image", "classification"),
    T("food", "Computer vision", "food recognition, food, recipe, nutrition, calorie", "food images, food", "recipes, dishes, nutrition", "", "food class", None),
    T("wine quality", "Food science", "wine, wine quality", "wine quality, wine", "alcohol, acidity", "acidity, sugar, ph, alcohol", "quality", "tabular", "regression"),
    T("speech recognition", "Speech and audio", "speech recognition, speech to text, transcription, voice recognition, asr", "speech recognition, spoken audio, speech corpus", "librispeech, transcripts, audiobooks", "audio", "transcript", "audio", "speech_recognition"),
    T("speech emotion", "Speech and audio", "speech emotion, voice emotion, emotion from speech", "speech emotion, emotional speech", "audio-visual, actors", "audio", "emotion", "audio", "classification", BIOMETRIC),
    T("speaker", "Speech and audio", "speaker identification, speaker recognition, accent, speaker", "speaker identification, accents", "voice, english accents", "audio", "speaker", "audio", "classification", BIOMETRIC),
    T("music", "Speech and audio", "music, music genre, song, musical, audio classification, instrument", "music, music genre, musical instruments", "audio, notes, drum", "audio", "genre", "audio"),
    T("video understanding", "Computer vision", "video classification, action recognition, video, activity in video", "action recognition, human action videos", "video clips, youtube", "", "action", "video", "classification"),
    T("image captioning", "Computer vision", "image captioning, image caption, visual question answering, vqa", "image captions, visual question answering", "vision language", "", "caption", "multimodal"),
    # Recommendation, games
    T("movie recommendation", "Recommender systems", "movie recommendation, recommender, recommendation system, recommendation, collaborative filtering, movie rating, movie", "movie ratings, movielens, recommender", "users, items, ratings, reviews", "user, item, timestamp", "rating", "tabular", "recommendation"),
    T("sports", "Sports", "football, cricket, sports, basketball, baseball, soccer, match outcome, player performance", "sports, football, cricket, baseball, basketball", "players, matches, league", "team, player, score", "winner, score", "tabular"),
    T("games", "Games", "game playing, atari, chess, starcraft", "games, atari, starcraft", "gameplay, reinforcement learning", "", "", None),
    T("titanic survival", "Social sciences", "titanic, survival prediction", "titanic, passenger survival", "passengers", "age, sex, class, fare", "survived", "tabular", "classification"),
)

DOMAIN_WORDS: dict[str, tuple[str, ...]] = {
    "Healthcare": ("medical", "clinical", "hospital", "health", "healthcare", "patient", "surgery"),
    "Finance and economics": ("finance", "financial", "bank", "banking", "economic", "economics", "market"),
    "Education": ("education", "educational", "school", "university", "teaching", "learner"),
    "Agriculture": ("agricultural", "agriculture", "farm", "livestock"),
    "Climate and environment": ("environment", "environmental", "ecology", "ecological"),
    "Natural language processing": ("text", "language", "linguistic", "document"),
    "Computer vision": ("image", "images", "visual", "photo", "vision"),
    "Social sciences": ("social", "political", "survey", "society"),
    "Robotics": ("robot", "robotic", "drone", "uav"),
    "Energy": ("energy", "electric", "power"),
}

# phrase -> (task, is the phrase explicit about the task?)
TASK_PATTERNS: tuple[tuple[str, str, bool], ...] = (
    (r"\bobject detection\b|\blane detection\b", "object_detection", True),
    (r"\b(semantic|instance|image|medical image) segmentation\b", "image_segmentation", True),
    (r"\bsummari[sz](ation|ing|e)\b", "summarization", True),
    (r"\bmachine translation\b|\btranslat(e|ion|ing)\b", "translation", True),
    (r"\bquestion[- ]answering\b|\breading comprehension\b|\bchat ?bot\b", "question_answering", True),
    (r"\bnamed[- ]entity\b|\bentity recognition\b", "named_entity_recognition", True),
    (r"\bspeech recognition\b|\bspeech[- ]to[- ]text\b|\btranscription\b", "speech_recognition", True),
    (r"\btext generation\b|\blanguage model(l?ing)?\b", "text_generation", True),
    (r"\breinforcement learning\b", "reinforcement_learning", True),
    (r"\brecommend(ation|er|ing)?\b|\bcollaborative filtering\b", "recommendation", True),
    (r"\banomal(y|ies)\b|\boutlier detection\b|\bintrusion detection\b", "anomaly_detection", True),
    (r"\bcluster(ing)?\b|\bcustomer segmentation\b|\bmarket segmentation\b", "clustering", True),
    (r"\bforecast(ing|s)?\b|\btime[- ]series\b", "forecasting", True),
    (r"\bregression\b", "regression", True),
    (r"\bclassif(y|ication|ying|ier)\b|\bsentiment\b|\bdiagnos(is|e|ing)\b", "classification", True),
    (r"\b(price|cost|salary|yield|consumption|demand|score|temperature|age|charges)\b.*\bpredict|"
     r"\bpredict\w*\b.*\b(price|cost|salary|yield|consumption|demand|score|temperature|charges)s?\b",
     "regression", False),
    (r"\b(detect|recogni|identif)\w*\b", "classification", False),
)

MODALITY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(images?|photos?|pictures?|x-?rays?|mri|ct scans?|radiographs?|mammogra\w+|visual|vision)\b", "image"),
    (r"\b(videos?|footage|surveillance)\b", "video"),
    (r"\b(audio|speech|voice|acoustic|sound|spoken)\b", "audio"),
    (r"\b(time[- ]series|sensor readings|hourly|daily readings)\b", "time_series"),
    (r"\b(satellite|geospatial|gis)\b", "geospatial"),
    (r"\b(knowledge graph|graph neural|social network graph|molecular graph)\b", "graph"),
    (r"\b(text|tweets?|documents?|articles?|reviews?|comments?|corpus|nlp)\b", "text"),
    (r"\b(tabular|structured data|spreadsheet|survey data|records)\b", "tabular"),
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
