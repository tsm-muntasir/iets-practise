"""Seed the IELTS Speaking practice question bank

Original practice questions written for this product. They are not taken from real IELTS papers.
A qualified instructor should review them before public launch. After this, content is managed by
admins (Phase 9), and this file is not edited again.

Revision ID: 0006_seed_ielts_content
Revises: 0005_ielts_exam
Create Date: 2026-12-15
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0006_seed_ielts_content"
down_revision: str | None = "0005_ielts_exam"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PART1 = {
    "hometown": [
        "Where is your hometown, and what is it like?",
        "What do you like most about the place where you grew up?",
        "Has your hometown changed much since you were a child?",
        "Would you recommend your hometown to a visitor? Why?",
        "Do you think you will live in your hometown in the future?",
    ],
    "work and study": [
        "Do you work or are you a student at the moment?",
        "What do you enjoy most about your work or studies?",
        "Why did you choose that job or subject?",
        "Is there anything you find difficult about it?",
        "What would you like to do in the future?",
    ],
    "home": [
        "Do you live in a house or an apartment?",
        "Which room in your home do you spend the most time in?",
        "What do you like about the area where you live?",
        "Is there anything you would change about your home?",
        "Who do you live with, and do you get along well?",
    ],
    "free time": [
        "What do you usually do in your free time?",
        "Do you prefer spending free time alone or with other people?",
        "Is there a hobby you would like to try in the future?",
        "Did you have different hobbies when you were younger?",
        "How much free time do you have during a normal week?",
    ],
    "food": [
        "What kind of food do you enjoy eating most?",
        "Do you like cooking, or do you prefer someone else to cook?",
        "Is there any food you disliked as a child but like now?",
        "How often do you eat out, and where do you usually go?",
        "Do people in your country eat differently from how they did in the past?",
    ],
    "technology": [
        "How often do you use a computer or a smartphone?",
        "What do you mostly use your phone for?",
        "Do you think people spend too much time on their devices?",
        "Is there a piece of technology you could not live without?",
        "How do you usually learn to use a new device or app?",
    ],
    "transport": [
        "How do you usually travel to work or school?",
        "What kinds of public transport are there where you live?",
        "Do you prefer travelling by yourself or with others?",
        "Have the roads or transport in your area changed in recent years?",
        "Would you like to own a car in the future? Why?",
    ],
    "weather": [
        "What is the weather usually like where you live?",
        "Which season do you like best, and why?",
        "Does the weather affect your mood or your plans?",
        "What do you usually do on a rainy day?",
        "Is the weather today different from what you expected?",
    ],
    "shopping": [
        "Do you enjoy shopping? Why or why not?",
        "Do you prefer shopping online or in a shop?",
        "What was the last thing you bought that you were pleased with?",
        "Do you usually plan what you will buy, or decide in the shop?",
        "Where do people in your area usually go to shop?",
    ],
    "reading and media": [
        "Do you enjoy reading? What do you read most?",
        "Do you prefer watching films or reading books?",
        "How do you usually get the news?",
        "Did you read more or less when you were younger?",
        "What kind of programmes do people in your country like to watch?",
    ],
}

# Each cue card: prompt, three bullet points, a closing line, and Part 3 follow-up questions on the same theme.
CARDS = [
    (
        "an influential person",
        "Describe a person who has influenced your life.",
        ["who this person is", "how you know this person", "what qualities this person has"],
        "and explain why this person has influenced you.",
        [
            "Why do people need role models?",
            "How do famous people influence young people today?",
            "Do you think the people who influence us change as we get older?",
            "Has social media changed the way people influence each other?",
            "Should schools teach children about people worth admiring?",
        ],
    ),
    (
        "a place you visited",
        "Describe a place you have visited that you would like to go back to.",
        ["where it is", "when you went there", "what you did there"],
        "and explain why you would like to return.",
        [
            "Why do people like to travel to other places?",
            "What are the benefits and drawbacks of tourism for a local area?",
            "Do you think travelling is more enjoyable alone or in a group?",
            "How has the way people plan trips changed over the years?",
            "Should governments protect places that attract many visitors?",
        ],
    ),
    (
        "a skill you learned",
        "Describe a skill you learned that you are proud of.",
        ["what the skill is", "how you learned it", "who helped you learn it"],
        "and explain why it is important to you.",
        [
            "Which skills are most useful for young people today?",
            "Is it better to learn a skill from a teacher or by yourself?",
            "Do you think people learn skills more slowly as they get older?",
            "How can employers help workers to develop new skills?",
            "Are practical skills as valuable as academic knowledge?",
        ],
    ),
    (
        "a meal",
        "Describe a meal that you remember well.",
        ["where and when you had it", "who you ate with", "what you ate"],
        "and explain why it was memorable.",
        [
            "Why do food and eating together matter in many cultures?",
            "Are family meals less common than they used to be?",
            "How has the food people eat changed in your country?",
            "Do you think people should learn to cook at school?",
            "What influences the choices people make about what to eat?",
        ],
    ),
    (
        "a useful object",
        "Describe a piece of technology that you find useful.",
        ["what it is", "how often you use it", "what you use it for"],
        "and explain why it is useful to you.",
        [
            "How has technology changed the way people work?",
            "Do you think older people find new technology harder to use?",
            "Are there any disadvantages to relying on technology?",
            "How might technology change education in the future?",
            "Who should be responsible for teaching people to use technology safely?",
        ],
    ),
    (
        "helping someone",
        "Describe a time when you helped someone.",
        ["who you helped", "how you helped them", "why they needed help"],
        "and explain how you felt afterwards.",
        [
            "Why do some people volunteer to help others?",
            "Should helping others be taught to children?",
            "Do you think people help each other less in big cities?",
            "What kinds of help should a government provide, and what should be left to individuals?",
            "How can a community encourage people to help one another?",
        ],
    ),
    (
        "a book or film",
        "Describe a book or a film that you enjoyed.",
        ["what it was about", "when you read or watched it", "who recommended it"],
        "and explain why you enjoyed it.",
        [
            "Why do people enjoy stories?",
            "Do films and books affect how people think?",
            "Are books likely to disappear in the future?",
            "What can people learn from stories about other cultures?",
            "Should young people be encouraged to read more than they watch?",
        ],
    ),
    (
        "a celebration",
        "Describe a celebration or festival that is important in your country.",
        ["what the occasion is", "what people do", "how you usually take part"],
        "and explain why it is important.",
        [
            "Why do societies have festivals and traditions?",
            "Are traditional celebrations changing in your country?",
            "Do you think young people value traditions as much as older people?",
            "How can festivals help a community?",
            "Is it a problem when celebrations become very commercial?",
        ],
    ),
    (
        "a journey",
        "Describe a journey that you found interesting.",
        ["where you went", "how you travelled", "who you were with"],
        "and explain what made it interesting.",
        [
            "How has transport changed life in your country?",
            "Do people travel more for work or for pleasure?",
            "What are the advantages of travelling by public transport?",
            "How could cities reduce traffic problems?",
            "Will people travel less in the future because of technology?",
        ],
    ),
    (
        "a teacher",
        "Describe a teacher who taught you something valuable.",
        ["who the teacher was", "what they taught you", "what they were like as a person"],
        "and explain why their teaching was valuable.",
        [
            "What makes someone a good teacher?",
            "How has the role of teachers changed in recent years?",
            "Is the quality of a teacher more important than the school's facilities?",
            "Should students be able to choose everything they study?",
            "How might education be different in fifty years?",
        ],
    ),
]


def _key(text: str) -> str:
    return text.strip().lower()


def upgrade() -> None:
    questions = sa.table(
        "ielts_questions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("part", sa.Integer),
        sa.column("topic", sa.String),
        sa.column("text", sa.String),
        sa.column("text_key", sa.String),
        sa.column("difficulty", sa.Integer),
    )
    cards = sa.table(
        "cue_cards",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("topic", sa.String),
        sa.column("prompt", sa.String),
        sa.column("bullet_points", pg.JSONB),
        sa.column("closing_prompt", sa.String),
        sa.column("difficulty", sa.Integer),
    )
    links = sa.table(
        "cue_card_questions",
        sa.column("cue_card_id", sa.Uuid(as_uuid=True)),
        sa.column("question_id", sa.Uuid(as_uuid=True)),
        sa.column("position", sa.Integer),
    )

    q_rows, c_rows, l_rows = [], [], []
    for topic, items in PART1.items():
        for text in items:
            q_rows.append(
                {
                    "id": uuid.uuid4(),
                    "part": 1,
                    "topic": topic,
                    "text": text,
                    "text_key": _key(text),
                    "difficulty": 2,
                }
            )
    for topic, prompt, bullets, closing, part3 in CARDS:
        card_id = uuid.uuid4()
        c_rows.append(
            {
                "id": card_id,
                "topic": topic,
                "prompt": prompt,
                "bullet_points": bullets,
                "closing_prompt": closing,
                "difficulty": 2,
            }
        )
        for position, text in enumerate(part3):
            qid = uuid.uuid4()
            q_rows.append(
                {"id": qid, "part": 3, "topic": topic, "text": text, "text_key": _key(text), "difficulty": 3}
            )
            l_rows.append({"cue_card_id": card_id, "question_id": qid, "position": position})
    op.bulk_insert(questions, q_rows)
    op.bulk_insert(cards, c_rows)
    op.bulk_insert(links, l_rows)


def downgrade() -> None:
    op.execute("DELETE FROM cue_card_questions")
    op.execute("DELETE FROM cue_cards WHERE source = 'seed'")
    op.execute("DELETE FROM ielts_questions WHERE source = 'seed'")
