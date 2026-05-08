import asyncio
import os
import uuid
from datetime import datetime, timezone
from passlib.context import CryptContext
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).parent / ".env", override=True)

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

DEMOS = [
    {
        "name": "Aria", "age": 27, "gender": "female", "looking_for": "male",
        "bio": "Architect by day, vinyl hunter by night. Big fan of slow mornings and long walks at dusk.",
        "interests": ["architecture", "vinyl", "hiking", "espresso"], "mood": "curious",
        "photo": "https://images.pexels.com/photos/2911345/pexels-photo-2911345.jpeg",
    },
    {
        "name": "Mira", "age": 24, "gender": "female", "looking_for": "male",
        "bio": "Marine biologist. I once swam with a manta ray — I'd love to tell you the story.",
        "interests": ["ocean", "diving", "documentary films", "matcha"], "mood": "adventurous",
        "photo": "https://images.pexels.com/photos/25485295/pexels-photo-25485295.jpeg",
    },
    {
        "name": "Iris", "age": 29, "gender": "female", "looking_for": "any",
        "bio": "Poet. Café-collector. I write in the margins of books and apologize for nothing.",
        "interests": ["poetry", "bookshops", "rain", "jazz"], "mood": "thoughtful",
        "photo": "https://images.pexels.com/photos/29795539/pexels-photo-29795539.jpeg",
    },
    {
        "name": "Nova", "age": 26, "gender": "female", "looking_for": "male",
        "bio": "Climber and ceramicist. I'd rather get lost than read the map.",
        "interests": ["climbing", "ceramics", "road trips", "wine"], "mood": "playful",
        "photo": "https://images.pexels.com/photos/30124421/pexels-photo-30124421.jpeg",
    },
    {
        "name": "Sienna", "age": 31, "gender": "female", "looking_for": "any",
        "bio": "UX designer who thinks the best interfaces are conversations. Sourdough optional.",
        "interests": ["design", "baking", "bouldering", "podcasts"], "mood": "warm",
        "photo": "https://images.pexels.com/photos/3779537/pexels-photo-3779537.jpeg",
    },
    {
        "name": "Lila", "age": 28, "gender": "female", "looking_for": "any",
        "bio": "Indie filmmaker. I find stories in strangers' eyes and stale coffee in mine.",
        "interests": ["filmmaking", "travel", "cooking", "thrift shopping"], "mood": "curious",
        "photo": "https://images.pexels.com/photos/4937224/pexels-photo-4937224.jpeg",
    },
    {
        "name": "Kai", "age": 30, "gender": "male", "looking_for": "female",
        "bio": "Startup founder, terrible cook, decent dancer. Take me to your favorite bookstore.",
        "interests": ["startups", "dancing", "books", "running"], "mood": "ambitious",
        "photo": "https://images.pexels.com/photos/1681010/pexels-photo-1681010.jpeg",
    },
    {
        "name": "Theo", "age": 27, "gender": "male", "looking_for": "female",
        "bio": "Jazz pianist & ER nurse. I'm fluent in two languages: music and improvisation.",
        "interests": ["jazz", "medicine", "cycling", "ramen"], "mood": "warm",
        "photo": "https://images.pexels.com/photos/220453/pexels-photo-220453.jpeg",
    },
    {
        "name": "Ren", "age": 32, "gender": "male", "looking_for": "any",
        "bio": "Architect of small things. I believe in long letters and short coffee dates.",
        "interests": ["architecture", "letters", "espresso", "travel"], "mood": "thoughtful",
        "photo": "https://images.pexels.com/photos/91227/pexels-photo-91227.jpeg",
    },
    {
        "name": "Soren", "age": 29, "gender": "male", "looking_for": "any",
        "bio": "Game designer with a soft spot for bad puns and old typewriters.",
        "interests": ["games", "writing", "vinyl", "coffee"], "mood": "playful",
        "photo": "https://images.pexels.com/photos/769745/pexels-photo-769745.jpeg",
    },
    {
        "name": "Eli", "age": 26, "gender": "male", "looking_for": "female",
        "bio": "Astrophysics PhD. I spend nights with telescopes; days looking for someone who points up.",
        "interests": ["astronomy", "tea", "cinema", "hiking"], "mood": "curious",
        "photo": "https://images.pexels.com/photos/733872/pexels-photo-733872.jpeg",
    },
    {
        "name": "Jude", "age": 28, "gender": "non-binary", "looking_for": "any",
        "bio": "Tattoo artist + amateur botanist. My apartment is half plants, half unfinished paintings.",
        "interests": ["tattoo art", "plants", "painting", "vinyl"], "mood": "creative",
        "photo": "https://images.pexels.com/photos/1043471/pexels-photo-1043471.jpeg",
    },
]


async def seed():
    client = AsyncIOMotorClient(os.environ["MONGO_URL"].strip())
    db = client[os.environ["DB_NAME"].strip()]

    inserted = 0

    for d in DEMOS:
        email = f"{d['name'].lower()}@lumora.demo"

        if await db.users.find_one({"email": email}, {"_id": 0}):
            continue

        user = {
            "id": str(uuid.uuid4()),
            "email": email,
            "password_hash": pwd.hash("demo-no-login"),
            "name": d["name"],
            "age": d["age"],
            "gender": d["gender"],
            "looking_for": d["looking_for"],
            "bio": d["bio"],
            "interests": d["interests"],
            "mood": d["mood"],
            "photos": [d["photo"]],
            "is_demo": True,
            "premium": False,
            "onboarded": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        await db.users.insert_one(user)
        inserted += 1

    print(f"Seeded {inserted} demo profiles. Total users in db: {await db.users.count_documents({})}")

    client.close()


if __name__ == "__main__":
    asyncio.run(seed())
