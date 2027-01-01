from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Scenario

# Prompt templates are the partner's lines: the app voices them and the learner answers, so each
# template must read as the partner's question or statement, never as the learner's own sentence.
# Three families (direct / angle / premise) at three levels. Level caps: Lv1 <= 8 words,
# Lv2 <= 14 words, Lv3 free but no stacked clauses. Every template carries 1-2 slots with >= 4
# values so pick_prompt can rotate them; slots swap time / object / quantity / detail only,
# never the task type. hintZh tells the learner what to do after hearing the line.
# A pronoun clitic right after an opening subordinator ("Since we're ...") is voiced as one
# ~120 ms beat, so such a template opens with the clitic and moves the subordinator behind it.
SCENARIOS: list[dict] = [
    {
        "slug": "daily.greeting",
        "domain": "daily",
        "title_en": "Greetings & Introductions",
        "role_prompt": "A friendly neighbour meeting you in the hallway.",
        "goal": "打招呼与自我介绍",
        "chunk_seeds": [
            {"text_en": "I don't think we've met. I'm ...", "intent_zh": "初次见面自我介绍"},
            {"text_en": "How has your week been so far?", "intent_zh": "寒暄近况"},
            {"text_en": "Nice to finally meet you.", "intent_zh": "见面礼节"},
            {"text_en": "I live just upstairs.", "intent_zh": "说明住处"},
            {"text_en": "Let me know if you need anything.", "intent_zh": "表示愿意帮忙"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "确认对方身份后自我介绍",
                "template": "Hi, are you {who}?",
                "slots": {
                    "who": [
                        "the new neighbour",
                        "from upstairs",
                        "a friend of Tom",
                        "the new tenant",
                    ]
                },
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "用一句简短的话回应并反问",
                "template": "Do you like {place}?",
                "slots": {
                    "place": ["this building", "the neighbourhood", "your new flat", "this street"]
                },
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "先接受前提，再说自己的情况",
                "template": "You're new here. How is {place}?",
                "slots": {"place": ["the new flat", "the building", "this area", "your week"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "回应对方自我介绍，再说自己是谁",
                "template": "Hi, I don't think we've met. I'm {who}.",
                "slots": {
                    "who": [
                        "your new neighbour",
                        "Tom's colleague",
                        "the new tenant",
                        "the guy from upstairs",
                    ]
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "回答近况，再反问一句",
                "template": "How has your {period} been so far?",
                "slots": {"period": ["week", "first week", "month", "weekend"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "接住对方的前提，说自己的感受",
                "template": "So you just moved in. How do you like {place}?",
                "slots": {
                    "place": ["the building", "the area", "your new place", "this neighbourhood"]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "完整介绍自己并说明住处",
                "template": "Hi, I don't think we've met yet. I'm {who}, and I live {where}.",
                "slots": {
                    "who": [
                        "your new neighbour",
                        "Tom's colleague",
                        "the new tenant",
                        "your neighbour from upstairs",
                    ],
                    "where": [
                        "upstairs",
                        "two doors down",
                        "on the third floor",
                        "in the corner flat",
                    ],
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "回答居住时长与感受",
                "template": "How long have you been {place}, and how are you finding it so far?",
                "slots": {
                    "place": [
                        "in this building",
                        "in the area",
                        "on this street",
                        "in the neighbourhood",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "顺着对方的前提说近况",
                "template": "We're neighbours now, so how has {period} been for you?",
                "slots": {
                    "period": ["your first week", "the move", "your new routine", "this month"]
                },
            },
        ],
    },
    {
        "slug": "daily.smalltalk",
        "domain": "daily",
        "title_en": "Small Talk",
        "role_prompt": "A colleague chatting by the coffee machine.",
        "goal": "天气/周末/近况闲聊",
        "chunk_seeds": [
            {"text_en": "The weather has been all over the place lately.", "intent_zh": "聊天气"},
            {"text_en": "I finally got around to ...", "intent_zh": "说周末做了某事"},
            {"text_en": "How was your weekend?", "intent_zh": "问周末过得怎样"},
            {"text_en": "Same here, it's been a long week.", "intent_zh": "表示同感"},
            {"text_en": "Anything fun planned for the weekend?", "intent_zh": "反问计划"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "用一两句说周末或今天怎样",
                "template": "How was your {period}?",
                "slots": {"period": ["weekend", "week", "morning", "day off"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "回答天气并反问对方那边",
                "template": "Is it {weather} where you are?",
                "slots": {"weather": ["cold", "rainy", "sunny", "windy"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "接住天气前提说自己的看法",
                "template": "It's {weather} today. Do you like it?",
                "slots": {"weather": ["cold", "rainy", "sunny", "windy"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说周末做了什么或休息得怎样",
                "template": "How was your weekend? Did you get {activity}?",
                "slots": {"activity": ["any rest", "much done", "out at all", "any time off"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "回应天气的影响并说自己的做法",
                "template": "The weather has been {weather} lately. Does it bother you?",
                "slots": {"weather": ["awful", "unpredictable", "freezing", "really wet"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "先说这段时间在忙什么",
                "template": "You look tired. Was your {period} busy?",
                "slots": {"period": ["week", "weekend", "morning", "day"]},
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "交换近况并说一件具体的事",
                "template": "How has your week been? I finally got around to {task}.",
                "slots": {
                    "task": [
                        "cleaning the flat",
                        "sorting my photos",
                        "fixing my bike",
                        "booking a trip",
                    ]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说坏天气期间自己做了什么",
                "template": "The weather has been all over the place. What did you do {when}?",
                "slots": {
                    "when": [
                        "on the weekend",
                        "on your day off",
                        "last Sunday",
                        "that rainy afternoon",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "说周末的计划或打算",
                "template": "Since it's almost the weekend, do you have {plan}?",
                "slots": {
                    "plan": [
                        "any plans",
                        "anything fun lined up",
                        "anything special planned",
                        "a trip planned",
                    ]
                },
            },
        ],
    },
    {
        "slug": "daily.plans",
        "domain": "daily",
        "title_en": "Making Plans",
        "role_prompt": "A friend who wants to make weekend plans with you.",
        "goal": "说自己的安排与邀约",
        "chunk_seeds": [
            {"text_en": "I'm thinking about ... this weekend.", "intent_zh": "说打算"},
            {"text_en": "Do you want to join me?", "intent_zh": "发出邀约"},
            {"text_en": "I'm free on Saturday afternoon.", "intent_zh": "说自己的空闲时间"},
            {"text_en": "Let's meet around noon.", "intent_zh": "约定时间"},
            {"text_en": "I can pick you up if you like.", "intent_zh": "提供方便"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说自己的安排",
                "template": "What are you doing {when}?",
                "slots": {"when": ["this weekend", "tomorrow", "on Saturday", "tonight"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "接受或婉拒邀约并说明",
                "template": "Do you want to {activity} with me?",
                "slots": {"activity": ["grab lunch", "see a film", "go for a walk", "play tennis"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "回应邀约并给自己的时间",
                "template": "I'm free {when}. Do you want to meet?",
                "slots": {
                    "when": ["on Saturday", "tomorrow morning", "this afternoon", "on Sunday"]
                },
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "回应邀约并说自己的打算",
                "template": "I'm thinking about {activity} this weekend. Want to join?",
                "slots": {
                    "activity": [
                        "hiking",
                        "trying that new cafe",
                        "watching a match",
                        "visiting my parents",
                    ]
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "说自己的空闲时间并提建议",
                "template": "Are you free {when}? I could use some company.",
                "slots": {
                    "when": [
                        "on Saturday",
                        "on Sunday morning",
                        "tomorrow afternoon",
                        "on Friday evening",
                    ]
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "接住理由并提出自己的计划",
                "template": "We haven't met for a while. Shall we {activity}?",
                "slots": {
                    "activity": ["grab a coffee", "have lunch", "go for a run", "watch a film"]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "回应计划并给出自己的时间",
                "template": "I'm planning to {activity} this weekend. Would you like to come along?",
                "slots": {
                    "activity": [
                        "drive to the coast",
                        "try the new climbing gym",
                        "visit a market",
                        "cycle around the lake",
                    ]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说自己的时间并确认集合方式",
                "template": "I've got {time} free this weekend. What works best for you?",
                "slots": {
                    "time": [
                        "Saturday morning",
                        "the whole of Sunday",
                        "Saturday evening",
                        "Sunday afternoon",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "表明态度并补充一个条件",
                "template": "If the weather holds, I'd like to {activity}. Are you in?",
                "slots": {
                    "activity": [
                        "have a picnic",
                        "walk by the river",
                        "take some photos",
                        "rent a boat",
                    ]
                },
            },
        ],
    },
    {
        "slug": "daily.opinion",
        "domain": "daily",
        "title_en": "Likes & Dislikes",
        "role_prompt": "A friend asking what you thought of a film.",
        "goal": "表达喜欢/不喜欢及理由",
        "chunk_seeds": [
            {"text_en": "What I liked most was ...", "intent_zh": "说喜欢的地方"},
            {"text_en": "It didn't really work for me because ...", "intent_zh": "委婉说不喜欢"},
            {"text_en": "I'd give it three out of five.", "intent_zh": "给出评价"},
            {"text_en": "The ending felt a bit rushed.", "intent_zh": "说具体不足"},
            {"text_en": "Would you watch it again?", "intent_zh": "反问对方"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说喜欢或不喜欢，给一句理由",
                "template": "Did you like the {thing}?",
                "slots": {"thing": ["film", "book", "show", "ending"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说出一个具体的地方",
                "template": "What was {aspect}?",
                "slots": {
                    "aspect": [
                        "the best part",
                        "the story about",
                        "your favourite scene",
                        "the main idea",
                    ]
                },
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "回应别人的看法并给理由",
                "template": "Everyone says the {thing} is great. Do you agree?",
                "slots": {"thing": ["film", "book", "show", "series"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "给评价并说一个理由",
                "template": "What did you think of the {thing}? I'm curious.",
                "slots": {"thing": ["film", "documentary", "series", "story"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "接住对方的偏好说自己的看法",
                "template": "{aspect} was my favourite part. What about you?",
                "slots": {"aspect": ["The music", "The acting", "The ending", "The setting"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "回应对方的否定并说自己的判断",
                "template": "It didn't really work for me because {reason}. Did you feel the same?",
                "slots": {
                    "reason": [
                        "it felt slow",
                        "the plot was thin",
                        "the ending was rushed",
                        "the acting felt flat",
                    ]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "评论细节并给出理由",
                "template": "So, what did you make of the film? Did {aspect} work for you?",
                "slots": {
                    "aspect": ["the ending", "the main character", "the pacing", "the twist"]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说出你的分数与理由",
                "template": "I'd give it {score} out of five because {reason}. Would you?",
                "slots": {
                    "score": ["two", "three", "four", "three and a half"],
                    "reason": [
                        "the story dragged",
                        "the acting was great",
                        "the ending was weak",
                        "the music carried it",
                    ],
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "回应外界评价，说值不值",
                "template": "Given how much people praise it, was {aspect} worth the hype for you?",
                "slots": {"aspect": ["the story", "the cast", "the soundtrack", "the whole film"]},
            },
        ],
    },
    {
        "slug": "daily.problem",
        "domain": "daily",
        "title_en": "Asking for Help",
        "role_prompt": "A friend you can ask for help with a small problem.",
        "goal": "描述一个麻烦并求助",
        "chunk_seeds": [
            {"text_en": "I'm stuck on ...", "intent_zh": "说明卡在哪"},
            {"text_en": "Could you give me a hand with ...?", "intent_zh": "请求帮助"},
            {"text_en": "It keeps happening every time.", "intent_zh": "说明反复出现"},
            {"text_en": "I've already tried ...", "intent_zh": "说明已试过"},
            {"text_en": "That's really helpful, thanks.", "intent_zh": "表示感谢"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说明你卡在哪",
                "template": "You look {state}. What's wrong?",
                "slots": {"state": ["stuck", "lost", "tired", "worried"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "承认问题并提出请求",
                "template": "Is it {thing} again?",
                "slots": {"thing": ["your bike", "the printer", "your phone", "that form"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "接住对方的话说明问题",
                "template": "You said {thing} broke. Can I help?",
                "slots": {"thing": ["the lock", "your laptop", "the tap", "the door"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "描述现象再求助",
                "template": "What's the problem with {thing}? Tell me what happens.",
                "slots": {"thing": ["your bike", "the settings", "the printer", "the login"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "说明出现频率与规律",
                "template": "Does it {problem} every time, or only sometimes?",
                "slots": {
                    "problem": ["stop halfway", "restart on its own", "freeze", "make a noise"]
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "说明试过之后的结果",
                "template": "You already tried {attempt}, right? What happened?",
                "slots": {
                    "attempt": [
                        "restarting it",
                        "changing the cable",
                        "updating the app",
                        "resetting it",
                    ]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "完整描述问题与起始时间",
                "template": "Tell me what happens with {thing}, and when it started.",
                "slots": {"thing": ["your bike", "the printer", "the login page", "the export"]},
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "收窄条件并说出你的判断",
                "template": "Does it only happen when {condition}? That changes what I'd check.",
                "slots": {
                    "condition": [
                        "you open two files",
                        "the laptop sleeps",
                        "you use that cable",
                        "the wifi drops",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "接受建议并补充信息",
                "template": "Since you already tried {attempt}, let's look at {area} instead.",
                "slots": {
                    "attempt": [
                        "restarting it",
                        "reinstalling the app",
                        "changing the cable",
                        "updating the driver",
                    ],
                    "area": ["the settings", "the logs", "the connection", "the file itself"],
                },
            },
        ],
    },
    {
        "slug": "client.confirm_requirements",
        "domain": "client",
        "title_en": "Confirming Requirements",
        "role_prompt": "A client who has just described a feature request.",
        "goal": "复述并确认需求，澄清歧义与边界",
        "chunk_seeds": [
            {"text_en": "So if I understand you correctly, ...", "intent_zh": "复述确认"},
            {"text_en": "Just to be clear, do you mean ...?", "intent_zh": "澄清歧义"},
            {"text_en": "What's the timeline for this?", "intent_zh": "问时间要求"},
            {"text_en": "Which part matters most to you?", "intent_zh": "问优先级"},
            {"text_en": "I'll write this up and send it over.", "intent_zh": "说明下一步"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "复述一遍需求确认",
                "template": "We need {feature}. Can you do that?",
                "slots": {
                    "feature": ["a login page", "email alerts", "a search box", "a weekly report"]
                },
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "复述并确认优先级",
                "template": "{feature} is the priority for us.",
                "slots": {
                    "feature": [
                        "The login page",
                        "Email alerts",
                        "The search box",
                        "The weekly report",
                    ]
                },
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "接住前提做一次确认",
                "template": "Before we go on, {feature} is the main thing.",
                "slots": {
                    "feature": [
                        "the login page",
                        "email alerts",
                        "the search box",
                        "the weekly report",
                    ]
                },
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "复述并澄清质量要求",
                "template": "We need {feature}, and it should be {quality}.",
                "slots": {
                    "feature": [
                        "email alerts on every order",
                        "a search page for invoices",
                        "a weekly summary",
                        "a login for each client",
                    ],
                    "quality": [
                        "simple to use",
                        "ready this month",
                        "on mobile too",
                        "easy to change",
                    ],
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "复述优先级并确认理解",
                "template": "To be honest, {feature} matters more than {other}.",
                "slots": {
                    "feature": ["the search page", "the alerts", "the login flow", "the report"],
                    "other": ["the mobile view", "the export", "the design", "the admin page"],
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "复述并确认时间压力",
                "template": "We've been waiting for {feature} since {when}, so this is urgent.",
                "slots": {
                    "feature": ["the search page", "the alerts", "the report", "the login change"],
                    "when": [
                        "last month",
                        "the start of the year",
                        "the last release",
                        "our busy season",
                    ],
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "复述需求并复述边界",
                "template": "So what we need is {feature}; {other} can wait until later.",
                "slots": {
                    "feature": [
                        "email alerts on every order",
                        "a search page for invoices",
                        "a weekly summary",
                        "a login for each client",
                    ],
                    "other": [
                        "the mobile view",
                        "the export function",
                        "the admin panel",
                        "the archive",
                    ],
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "澄清模糊词并复述你的理解",
                "template": "When I say {term}, I mean {meaning}. Does that match what you'd build?",
                "slots": {
                    "term": ["fast", "soon", "simple", "clean"],
                    "meaning": ["under two seconds", "this week", "one screen", "no extra steps"],
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "确认本轮范围与后续",
                "template": "Since {constraint}, let's lock down {scope} in this round.",
                "slots": {
                    "constraint": [
                        "our deadline is tight",
                        "only one team is free",
                        "the design isn't final",
                        "the budget is fixed",
                    ],
                    "scope": ["the alerts only", "the search page", "the report", "the login flow"],
                },
            },
        ],
    },
    {
        "slug": "client.report_delivery",
        "domain": "client",
        "title_en": "Delivering Work",
        "role_prompt": "A client receiving a finished deliverable.",
        "goal": "说明交付内容、使用方式与注意事项",
        "chunk_seeds": [
            {"text_en": "What's included in this delivery is ...", "intent_zh": "说明交付范围"},
            {"text_en": "Please note that ...", "intent_zh": "提示注意事项"},
            {"text_en": "You can open it with ...", "intent_zh": "说明使用方式"},
            {"text_en": "Let me know if anything looks off.", "intent_zh": "邀请反馈"},
            {"text_en": "I can walk you through it on a call.", "intent_zh": "提供讲解"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说明交付状态",
                "template": "Is {item} ready?",
                "slots": {"item": ["the report", "the folder", "the file", "the page"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说明怎么打开使用",
                "template": "How do I open {item}?",
                "slots": {"item": ["the file", "the report", "the folder", "the link"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "说明里面包含什么",
                "template": "I got {item} this morning. What's in it?",
                "slots": {"item": ["the report", "the folder", "the file", "the link"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说明交付范围",
                "template": "Thanks for {item}. What exactly is included?",
                "slots": {"item": ["the report", "the folder", "the files", "the link"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "提示一个注意事项",
                "template": "Anything I should watch out for with {item}?",
                "slots": {"item": ["the export", "the data", "the mobile view", "the texts"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "说明兼容性与替代格式",
                "template": "My team uses {tool}, so will {item} work for them?",
                "slots": {
                    "tool": ["Excel", "Figma", "Slack", "Jira"],
                    "item": ["the file", "the report", "the folder", "the link"],
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "说明范围并点出一个注意点",
                "template": "Before I share {item} with {audience}, what's in it and what should I flag?",
                "slots": {
                    "item": ["the report", "the folder", "the files", "the summary"],
                    "audience": ["my manager", "the sales team", "the client", "the board"],
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说明还有哪些部分未完成",
                "template": "Is there anything in {item} that still needs {action}?",
                "slots": {
                    "item": ["the export", "the data", "the texts", "the mobile view"],
                    "action": ["manual work", "a final check", "your review", "another file"],
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "简要讲解交付内容",
                "template": "Since {constraint}, can you walk me through {item} quickly?",
                "slots": {
                    "constraint": [
                        "the meeting is tomorrow",
                        "I'm on a call later",
                        "I have five minutes",
                        "my team is waiting",
                    ],
                    "item": ["the report", "the folder", "the main page", "the data"],
                },
            },
        ],
    },
    {
        "slug": "client.raise_blocker",
        "domain": "client",
        "title_en": "Raising Blockers",
        "role_prompt": "A client waiting for progress on a blocked task.",
        "goal": "说明当前阻塞与需要客户配合的事项",
        "chunk_seeds": [
            {"text_en": "We're currently blocked by ...", "intent_zh": "说明阻塞"},
            {"text_en": "To move forward we need ... from your side.", "intent_zh": "提出配合要求"},
            {"text_en": "This will push the timeline by ...", "intent_zh": "说明影响"},
            {"text_en": "We've already worked around ...", "intent_zh": "说明已做的缓解"},
            {"text_en": "Can we get this by ...?", "intent_zh": "约定时间"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说明当前卡在哪",
                "template": "Any progress on {task}?",
                "slots": {"task": ["the import", "the testing", "the build", "the review"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说明对时间的影响",
                "template": "Are we still on time for {when}?",
                "slots": {"when": ["Friday", "the release", "next week", "the demo"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "说明需要客户配合的事项",
                "template": "You said you needed {item} from us. Which one?",
                "slots": {"item": ["the files", "the login", "the design", "the list"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说明阻塞原因",
                "template": "Why can't you start {task}? What's missing?",
                "slots": {"task": ["the import", "the testing", "the build", "the review"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "提出配合要求并约定时间",
                "template": "What do you need from {side}, and by when?",
                "slots": {"side": ["us", "our team", "the client side", "the business team"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "说明顺延与影响",
                "template": "If {cause} is still open, does {task} slip?",
                "slots": {
                    "cause": [
                        "the design review",
                        "the payment",
                        "the data access",
                        "the sign-off",
                    ],
                    "task": ["the release", "the testing", "the launch", "the handover"],
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "说明阻塞与所需配合",
                "template": "Walk me through what's blocking {task}, and what you need from us.",
                "slots": {"task": ["the import", "the testing", "the build", "the handover"]},
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说明已缓解与剩余需求",
                "template": "You mentioned a workaround for {issue}. What's still missing?",
                "slots": {
                    "issue": [
                        "the images",
                        "the broken link",
                        "the slow export",
                        "the duplicate rows",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "给出条件并说明能否保住原时间",
                "template": "If we get {item} to you by {when}, can we keep the original date?",
                "slots": {
                    "item": ["the approval", "the files", "the login details", "the feedback"],
                    "when": ["Friday", "this week", "the end of the month", "tomorrow noon"],
                },
            },
        ],
    },
    {
        "slug": "dev.standup",
        "domain": "dev",
        "title_en": "Daily Standup",
        "role_prompt": "A teammate at the morning standup.",
        "goal": "昨天做了什么、今天做什么、有无阻塞",
        "chunk_seeds": [
            {"text_en": "Yesterday I finished ...", "intent_zh": "说昨天进展"},
            {"text_en": "I'm blocked on ...", "intent_zh": "说阻塞"},
            {"text_en": "Today I'm going to ...", "intent_zh": "说今天的安排"},
            {"text_en": "Nothing is blocking me right now.", "intent_zh": "说明没有阻塞"},
            {"text_en": "I could use help with ...", "intent_zh": "明确请求帮助"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "用一句话说你昨天做了什么",
                "template": "What did you do {when}?",
                "slots": {"when": ["yesterday", "today", "last Friday", "this morning"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说说你手头在忙什么",
                "template": "{when}, what kept you busy?",
                "slots": {"when": ["yesterday", "today", "last Friday", "this morning"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "先听前提，再说你做了什么",
                "template": "You look busy. What did you do {when}?",
                "slots": {"when": ["yesterday", "today", "last Friday", "this morning"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说做了什么，以及是否有阻碍",
                "template": "What did you work on {when}, and is anything blocking you?",
                "slots": {"when": ["yesterday", "this morning", "last Friday", "this week"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "说说最花时间的事",
                "template": "{when}, what took most of your time?",
                "slots": {"when": ["yesterday", "this morning", "last Friday", "this week"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "先听前提，再说你在忙什么",
                "template": "Since the release is close, what are you doing {when}?",
                "slots": {"when": ["today", "this week", "this sprint", "this afternoon"]},
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "完整说清进展与阻碍",
                "template": "Could you walk me through what you got done {when} and whether anything's blocking you?",
                "slots": {
                    "when": ["yesterday", "this week", "since Monday", "over the last two days"]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说最花时间的部分和还剩什么",
                "template": "Looking back at {when}, what took most of your time and what's still open?",
                "slots": {"when": ["yesterday", "this week", "since Monday", "the last two days"]},
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "先听前提，再说你这边还剩什么",
                "template": "Given that we ship this Friday, what's still open on your side {when}?",
                "slots": {"when": ["right now", "as of today", "at this point", "so far"]},
            },
        ],
    },
    {
        "slug": "dev.clarify",
        "domain": "dev",
        "title_en": "Asking for Clarification",
        "role_prompt": "A teammate explaining something too fast.",
        "goal": "没听懂时请求澄清或确认",
        "chunk_seeds": [
            {"text_en": "Sorry, could you say that again more slowly?", "intent_zh": "请求重复"},
            {"text_en": "Do you mean the service or the database?", "intent_zh": "确认指代"},
            {"text_en": "Can you give me an example?", "intent_zh": "请求例子"},
            {"text_en": "I follow the first part, but not the rest.", "intent_zh": "说明听到哪"},
            {"text_en": "Let me repeat it back to check.", "intent_zh": "复述确认"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "请求对方再说一遍",
                "template": "The {thing} runs {when}.",
                "slots": {
                    "thing": ["job", "service", "worker", "queue"],
                    "when": [
                        "every minute",
                        "after each upload",
                        "on startup",
                        "when the cache is empty",
                    ],
                },
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "确认对方指的是哪一个",
                "template": "It hits {thing} and then {next}.",
                "slots": {
                    "thing": ["the queue", "the cache", "the worker", "the database"],
                    "next": ["the service", "the scheduler", "the proxy", "the retry"],
                },
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "确认自己听懂的部分",
                "template": "The {thing} is the problem, not the {other}.",
                "slots": {
                    "thing": ["service", "cache", "worker", "queue"],
                    "other": ["database", "proxy", "frontend", "scheduler"],
                },
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "请求重复并说出你听到的因果",
                "template": "So {action}, and that's why {result}.",
                "slots": {
                    "action": [
                        "it restarts on timeout",
                        "it drops the message",
                        "it keeps stale data",
                        "it retries the call",
                    ],
                    "result": [
                        "we lose the job",
                        "the page hangs",
                        "the count is wrong",
                        "we see duplicates",
                    ],
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "二选一确认",
                "template": "Do you mean the {thing} or the {other} is doing that?",
                "slots": {
                    "thing": ["service", "queue", "cache", "worker"],
                    "other": ["database", "scheduler", "proxy", "cron job"],
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "说出你卡住的位置",
                "template": "I lost you after {part}. Can you go back?",
                "slots": {
                    "part": ["the setup", "the config change", "the retry part", "the example"]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "复述顺序并确认",
                "template": "So {step} happens before {next}, and that's where the retry starts.",
                "slots": {
                    "step": ["the upload", "the queue write", "the cache fill", "the worker start"],
                    "next": [
                        "the queue write",
                        "the parsing",
                        "the database write",
                        "the response",
                    ],
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "复述你的猜测让对方确认",
                "template": "Just to check: {guess}. Is that what you mean?",
                "slots": {
                    "guess": [
                        "the retry fires before the write lands",
                        "the cache is filled too early",
                        "the worker picks the old job",
                        "the queue drops duplicates",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "请对方放慢再讲一遍",
                "template": "I'm new to {area}, so can you explain {part} once more, slowly?",
                "slots": {
                    "area": ["this service", "the pipeline", "the deployment", "the scheduler"],
                    "part": [
                        "the retry logic",
                        "the data flow",
                        "the queue setup",
                        "the cache layer",
                    ],
                },
            },
        ],
    },
    {
        "slug": "dev.explain_bug",
        "domain": "dev",
        "title_en": "Explaining a Bug",
        "role_prompt": "A teammate who has never seen this bug.",
        "goal": "用简单句说清一个问题的现象",
        "chunk_seeds": [
            {"text_en": "When I ..., it fails with ...", "intent_zh": "说明触发条件与现象"},
            {"text_en": "It happens only when ...", "intent_zh": "收窄范围"},
            {"text_en": "It started after ...", "intent_zh": "说明起始时间"},
            {"text_en": "I can reproduce it every time.", "intent_zh": "说明可复现"},
            {"text_en": "Here's the error message.", "intent_zh": "提供证据"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说明触发动作与现象",
                "template": "What happens when you {action}?",
                "slots": {"action": ["click save", "open the page", "upload a file", "refresh"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说明是不是已知问题",
                "template": "Is it a {kind} we know about?",
                "slots": {"kind": ["bug", "timeout", "warning", "crash"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "说明你看到的现象",
                "template": "You said the {page} fails. What do you see?",
                "slots": {"page": ["login page", "report page", "upload page", "settings page"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说清触发动作与报错",
                "template": "What exactly fails when you {action}?",
                "slots": {
                    "action": [
                        "click save",
                        "upload a large file",
                        "open two tabs",
                        "refresh the page",
                    ]
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "收窄发生条件",
                "template": "Does it happen every time, or only when {condition}?",
                "slots": {
                    "condition": [
                        "the file is large",
                        "two users log in",
                        "the laptop sleeps",
                        "the cache is empty",
                    ]
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "说明变化与用户受到的影响",
                "template": "You said it started after {change}. What changed for users?",
                "slots": {
                    "change": [
                        "the last deploy",
                        "the config update",
                        "the migration",
                        "the library upgrade",
                    ]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "按步骤说清复现路径",
                "template": "Walk me through what you do before {error} shows up.",
                "slots": {"error": ["the timeout", "the blank page", "the warning", "the error"]},
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说明已排除的可能",
                "template": "What did you already rule out, like {suspect}?",
                "slots": {"suspect": ["the database", "the network", "the cache", "the frontend"]},
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "基于证据给出你的判断",
                "template": "Given the logs show {evidence}, where would you look first?",
                "slots": {
                    "evidence": [
                        "the same error twice",
                        "the request repeated",
                        "a slow query",
                        "the retry firing",
                    ]
                },
            },
        ],
    },
    {
        "slug": "dev.disagree",
        "domain": "dev",
        "title_en": "Polite Disagreement",
        "role_prompt": "A teammate proposing an approach you doubt.",
        "goal": "委婉提出不同意见",
        "chunk_seeds": [
            {"text_en": "I see your point, but I'm worried that ...", "intent_zh": "先认同再反对"},
            {"text_en": "What if we tried ... instead?", "intent_zh": "提出替代"},
            {"text_en": "Have we considered ...?", "intent_zh": "提出被忽略的点"},
            {"text_en": "I might be missing something here.", "intent_zh": "留余地"},
            {"text_en": "Can we test it on a small scope first?", "intent_zh": "提出小步验证"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "委婉提出不同意见",
                "template": "I think we should {plan}.",
                "slots": {
                    "plan": [
                        "rewrite the module",
                        "use that library",
                        "drop the cache",
                        "ship this week",
                    ]
                },
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "提出一个替代做法",
                "template": "Let's just {plan} and see.",
                "slots": {
                    "plan": [
                        "copy the code",
                        "skip the tests",
                        "move the deadline",
                        "use the old table",
                    ]
                },
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "先认可再提问",
                "template": "The {plan} is faster. Should we go with it?",
                "slots": {"plan": ["shortcut", "new library", "single table", "manual step"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "先认同再提出担心",
                "template": "I think we should {plan}, because it's {reason}.",
                "slots": {
                    "plan": [
                        "rewrite the module",
                        "add the new library",
                        "drop the cache",
                        "move the release",
                    ],
                    "reason": [
                        "faster to maintain",
                        "less code",
                        "easier to test",
                        "what the client asked",
                    ],
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "提出替代并保留原有好处",
                "template": "What if we {plan} instead and keep {thing}?",
                "slots": {
                    "plan": [
                        "start with one screen",
                        "use the existing tool",
                        "split the release",
                        "add a flag",
                    ],
                    "thing": [
                        "the old flow",
                        "the manual step",
                        "the same deploy",
                        "the current tests",
                    ],
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "提出被忽略的风险",
                "template": "Since {point} is covered, we don't need {thing}.",
                "slots": {
                    "point": ["the migration", "the rollback", "the mobile view", "the support"],
                    "thing": [
                        "the extra layer",
                        "the new table",
                        "the separate page",
                        "the manual check",
                    ],
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "先认同再提小步方案",
                "template": "I'd {plan}, because {reason}.",
                "slots": {
                    "plan": [
                        "rewrite the module",
                        "add the new library",
                        "drop the cache",
                        "move the release",
                    ],
                    "reason": [
                        "the code is hard to test",
                        "the client asked for it",
                        "the old flow keeps breaking",
                        "we need speed",
                    ],
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "给出替代方案与保留项",
                "template": "Could we {plan} instead, and keep {thing} until the data arrives?",
                "slots": {
                    "plan": [
                        "start with one screen",
                        "use the existing tool",
                        "split the release",
                        "add a feature flag",
                    ],
                    "thing": [
                        "the old flow working",
                        "the deploy simple",
                        "the tests passing",
                        "the team unblocked",
                    ],
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "留余地并指出成立条件",
                "template": "Assuming {assumption}, is {plan} still safe?",
                "slots": {
                    "assumption": [
                        "only one client uses it",
                        "the data stays small",
                        "the API never changes",
                        "the team stays the same",
                    ],
                    "plan": ["this design", "the shortcut", "the shared table", "the manual step"],
                },
            },
        ],
    },
    {
        "slug": "dev.meeting_sync",
        "domain": "dev",
        "title_en": "Meeting Updates",
        "role_prompt": "A meeting where you are asked for a short update.",
        "goal": "会上简要汇报进展",
        "chunk_seeds": [
            {"text_en": "Quick update on ...", "intent_zh": "开始汇报"},
            {"text_en": "Next step is ...", "intent_zh": "说下一步"},
            {"text_en": "We're on track for ...", "intent_zh": "说明进度正常"},
            {"text_en": "There's one open question about ...", "intent_zh": "提出待决问题"},
            {"text_en": "I'll follow up after the meeting.", "intent_zh": "说明会后动作"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "汇报进展",
                "template": "What's the status of {task}?",
                "slots": {"task": ["the login page", "the report", "the fix", "the design"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说完成时间与下一步",
                "template": "When will {task} be done?",
                "slots": {"task": ["the fix", "the page", "the report", "the review"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "时间紧时就现有进度汇报",
                "template": "We're short on time. Status on {task}?",
                "slots": {"task": ["the fix", "the build", "the page", "the review"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "汇报进度与状态",
                "template": "Where are we on {task}? Short version, please.",
                "slots": {"task": ["the login page", "the report", "the migration", "the fix"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "说下一步并确认时间",
                "template": "Are we on track for {when}?",
                "slots": {"when": ["Friday", "the sprint end", "next week", "the release"]},
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "提出待决问题",
                "template": "There's one open question about {topic} before we ship.",
                "slots": {"topic": ["the data format", "the login flow", "the export", "the copy"]},
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "汇报进展与下一步",
                "template": "Quick update on {task}? What's done and what's next?",
                "slots": {"task": ["the login page", "the report", "the migration", "the fix"]},
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说进度与可能的风险",
                "template": "We're on track for {when}. What could still push us back?",
                "slots": {
                    "when": ["Friday's release", "the sprint end", "next Monday", "the demo"]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "说明计划如何变化",
                "template": "Since {change} came in, how does the plan change?",
                "slots": {
                    "change": ["the new scope", "the extra report", "the client call", "the outage"]
                },
            },
        ],
    },
    {
        "slug": "job.self_intro",
        "domain": "job",
        "title_en": "Self-Introduction",
        "role_prompt": "An interviewer who opens with 'tell me about yourself'.",
        "goal": "30 秒说清背景与当前角色",
        "chunk_seeds": [
            {"text_en": "I've been working as ... for ... years.", "intent_zh": "说背景与年限"},
            {"text_en": "What I'm looking for is ...", "intent_zh": "说求职意向"},
            {"text_en": "Right now I focus on ...", "intent_zh": "说当前职责"},
            {"text_en": "I'm based in ...", "intent_zh": "说所在地"},
            {"text_en": "Before that I worked on ...", "intent_zh": "说上一段经历"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "说你现在做什么",
                "template": "What do you do {now}?",
                "slots": {"now": ["right now", "at the moment", "these days", "for work"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说背景与年限",
                "template": "How long have you been {role}?",
                "slots": {
                    "role": ["a developer", "in this field", "in this team", "at this company"]
                },
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "先说背景与职责",
                "template": "You're a {role}. What do you build?",
                "slots": {"role": ["developer", "designer", "engineer", "consultant"]},
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说背景、年限与当前职责",
                "template": "You've been {role} for {years}. What do you focus on?",
                "slots": {
                    "role": [
                        "a backend developer",
                        "a frontend developer",
                        "a full-stack developer",
                        "a data engineer",
                    ],
                    "years": ["two years", "three years", "four years", "five years"],
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "说当前职责与上一段经历",
                "template": "What do you focus on {now}, and what came before?",
                "slots": {
                    "now": ["right now", "these days", "at the moment", "in your current role"]
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "连上岗位侧重说经验",
                "template": "This role is mostly about {topic}. What have you done in that area?",
                "slots": {
                    "topic": ["backend work", "mobile apps", "data pipelines", "product delivery"]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "30 秒自我介绍主干",
                "template": "So, {role} for the last few years. Tell me what you've built.",
                "slots": {
                    "role": [
                        "a backend developer",
                        "a frontend developer",
                        "a full-stack developer",
                        "a data engineer",
                    ]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说求职意向并连一段经历",
                "template": "What are you looking for in {area}?",
                "slots": {
                    "area": ["your next role", "your next team", "the next two years", "this move"]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "先听岗位背景，再说经验怎么用",
                "template": "We're building {product}. How does your experience fit?",
                "slots": {
                    "product": [
                        "a mobile product",
                        "a payment flow",
                        "a data platform",
                        "an internal tool",
                    ]
                },
            },
        ],
    },
    {
        "slug": "job.explain_experience",
        "domain": "job",
        "title_en": "Project Experience",
        "role_prompt": "An interviewer digging into one project on your resume.",
        "goal": "讲清背景、你的角色、结果",
        "chunk_seeds": [
            {"text_en": "The project was about ...", "intent_zh": "说项目背景"},
            {"text_en": "My part was to ...", "intent_zh": "说自己的职责"},
            {"text_en": "The result was ...", "intent_zh": "说结果"},
            {"text_en": "The hardest part was ...", "intent_zh": "说难点"},
            {"text_en": "If I did it again, I'd ...", "intent_zh": "说反思"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "用一句话说清项目是什么",
                "template": "What was the {item}?",
                "slots": {"item": ["project", "product", "team", "result"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "说你做了什么",
                "template": "What did you build {there}?",
                "slots": {"there": ["there", "on that project", "in that role", "with that team"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "说你在这个项目里的角色",
                "template": "You mention {project}. What was your part?",
                "slots": {
                    "project": ["the payment project", "the app", "the migration", "the redesign"]
                },
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "说背景与职责",
                "template": "This project was about {topic}. What was your part?",
                "slots": {"topic": ["payments", "bookings", "reporting", "onboarding"]},
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "说难点与怎么处理",
                "template": "What was the hardest part of {project}?",
                "slots": {
                    "project": ["that project", "the migration", "the redesign", "that release"]
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "说职责对应的结果",
                "template": "So your part was {role}. What was the result?",
                "slots": {
                    "role": ["the backend work", "the mobile app", "the data model", "the redesign"]
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "说背景与结果",
                "template": "What did {topic} change for the business?",
                "slots": {
                    "topic": [
                        "the checkout",
                        "the booking flow",
                        "the reporting tool",
                        "onboarding",
                    ]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "说你的反思",
                "template": "Looking back, what would you change about {aspect}?",
                "slots": {"aspect": ["the design", "the timeline", "the rollout", "the testing"]},
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "先听情境，再说你怎么保证进度",
                "template": "Given that {context}, how did you keep {aspect} on track?",
                "slots": {
                    "context": [
                        "the deadline moved twice",
                        "the team lost two people",
                        "the scope grew",
                        "the data was messy",
                    ],
                    "aspect": ["the timeline", "the quality", "the team", "the scope"],
                },
            },
        ],
    },
    {
        "slug": "job.ask_questions",
        "domain": "job",
        "title_en": "Asking Questions",
        "role_prompt": "An interviewer asking whether you have questions for them.",
        "goal": "提出 1-2 个有信息量的问题",
        "chunk_seeds": [
            {"text_en": "Could you tell me more about ...?", "intent_zh": "追问团队或业务细节"},
            {"text_en": "What does success look like in this role?", "intent_zh": "问岗位成功标准"},
            {"text_en": "How does the team handle ...?", "intent_zh": "问流程"},
            {"text_en": "What's the biggest challenge right now?", "intent_zh": "问当前挑战"},
            {"text_en": "What happens in the first three months?", "intent_zh": "问入职安排"},
        ],
        "prompts": [
            {
                "level": 1,
                "family": "direct",
                "hintZh": "提出一个关于团队或岗位的问题",
                "template": "Do you have any questions about {topic}?",
                "slots": {"topic": ["the team", "the role", "the product", "the process"]},
            },
            {
                "level": 1,
                "family": "angle",
                "hintZh": "追问一个具体细节",
                "template": "Anything you'd like to know about {topic}?",
                "slots": {"topic": ["the team", "the role", "the product", "the process"]},
            },
            {
                "level": 1,
                "family": "premise",
                "hintZh": "顺着对方说的状态提一个问题",
                "template": "We're {state} right now, so ask me anything.",
                "slots": {
                    "state": ["growing", "hiring", "changing our process", "reworking the product"]
                },
            },
            {
                "level": 2,
                "family": "direct",
                "hintZh": "追问流程或团队细节",
                "template": "Do you have questions about {topic} before we finish?",
                "slots": {
                    "topic": [
                        "the roadmap",
                        "the team setup",
                        "the review process",
                        "the on-call rotation",
                    ]
                },
            },
            {
                "level": 2,
                "family": "angle",
                "hintZh": "问流程或入职期待",
                "template": "Is there anything you'd like to know about {topic}?",
                "slots": {
                    "topic": [
                        "how the team plans",
                        "the release cycle",
                        "the first months",
                        "the way we work",
                    ]
                },
            },
            {
                "level": 2,
                "family": "premise",
                "hintZh": "顺着对方给的信息提问",
                "template": "Since the team is {size}, you might wonder about {process}.",
                "slots": {
                    "size": ["small", "growing fast", "spread across offices", "mostly remote"],
                    "process": ["code review", "planning", "the release", "on-call"],
                },
            },
            {
                "level": 3,
                "family": "direct",
                "hintZh": "追问细节及其影响",
                "template": "What would you like to know about {topic}, or anything else?",
                "slots": {
                    "topic": [
                        "the roadmap for next year",
                        "the way the team plans",
                        "the review process",
                        "the on-call rotation",
                    ]
                },
            },
            {
                "level": 3,
                "family": "angle",
                "hintZh": "问成功标准或入职安排",
                "template": "Any questions about {aspect} before we wrap up?",
                "slots": {
                    "aspect": [
                        "the role",
                        "the team",
                        "the first three months",
                        "how success is measured",
                    ]
                },
            },
            {
                "level": 3,
                "family": "premise",
                "hintZh": "先给观察再问挑战",
                "template": "We're {situation} right now, so is there anything you'd like to ask?",
                "slots": {
                    "situation": [
                        "growing quickly",
                        "reworking the platform",
                        "short on people",
                        "moving to a new process",
                    ]
                },
            },
        ],
    },
]


# Must-say points for the roleplay goals, drafted by scripts/gen_goal_points.py and proofread by
# hand. A point is the learner's own words, one or two key words, so the goal counts as covered
# when any of them comes back inside a differently worded sentence.
GOAL_POINTS: dict[str, list[dict]] = {
    "daily.greeting": [
        {"en": "hello", "zh": "打招呼"},
        {"en": "my name is", "zh": "介绍自己的名字"},
    ],
    "daily.opinion": [
        {"en": "I liked it", "zh": "表达喜欢"},
        {"en": "because it was ...", "zh": "说明理由"},
    ],
    "daily.plans": [
        {"en": "your weekend plan", "zh": "说周末安排"},
        {"en": "come with me", "zh": "发出邀约"},
    ],
    "daily.problem": [
        {"en": "I have a problem", "zh": "说明有麻烦"},
        {"en": "can you help me", "zh": "请求帮助"},
    ],
    "daily.smalltalk": [
        {"en": "weather today", "zh": "聊今天的天气"},
        {"en": "weekend plans", "zh": "说周末安排"},
        {"en": "your week", "zh": "问对方近况"},
    ],
    "dev.clarify": [
        {"en": "sorry, I didn't catch that", "zh": "没听清请再说"},
        {"en": "can you say that again", "zh": "请再说一遍"},
        {"en": "do you mean ...?", "zh": "确认对方意思"},
    ],
    "dev.disagree": [
        {"en": "I'm not sure this will work", "zh": "表示不确定可行"},
        {"en": "maybe we could try another way", "zh": "提出另一种做法"},
        {"en": "what do you think", "zh": "询问对方意见"},
    ],
    "dev.explain_bug": [
        {"en": "an error or crash", "zh": "说明错误现象"},
        {"en": "when it happens", "zh": "说明触发条件"},
    ],
    "dev.meeting_sync": [
        {"en": "progress so far", "zh": "说明目前进展"},
        {"en": "next step", "zh": "说明下一步计划"},
    ],
    "dev.standup": [
        {"en": "yesterday I did", "zh": "说昨天做了什么"},
        {"en": "today I will", "zh": "说今天要做什么"},
        {"en": "no blockers", "zh": "说明有无阻塞"},
    ],
    "client.confirm_requirements": [
        {"en": "restate the request", "zh": "复述需求"},
        {"en": "confirm understanding", "zh": "确认理解"},
        {"en": "ask about scope or edge cases", "zh": "澄清边界"},
    ],
    "client.raise_blocker": [
        {"en": "blocked on something", "zh": "说明当前阻塞"},
        {"en": "need you to provide", "zh": "请客户配合提供"},
    ],
    "client.report_delivery": [
        {"en": "here is the finished deliverable", "zh": "说明交付内容"},
        {"en": "how to use it", "zh": "说明使用方式"},
        {"en": "please note these cautions", "zh": "说明注意事项"},
    ],
    "job.ask_questions": [
        {"en": "about the role", "zh": "问岗位本身"},
        {"en": "about next steps", "zh": "问后续流程"},
    ],
    "job.explain_experience": [
        {"en": "the project background", "zh": "讲项目背景"},
        {"en": "your role in it", "zh": "说明你的角色"},
        {"en": "the result or outcome", "zh": "说明项目结果"},
    ],
    "job.self_intro": [
        {"en": "my background", "zh": "说明个人背景"},
        {"en": "my current role", "zh": "说明当前职位"},
    ],
}


def seed_scenarios(session: Session) -> None:
    existing = {row.slug: row for row in session.scalars(select(Scenario)).all()}
    for row in SCENARIOS:
        goal_points = GOAL_POINTS.get(row["slug"], [])
        current = existing.get(row["slug"])
        if current is None:
            session.add(Scenario(id=f"scenario:{row['slug']}", goal_points=goal_points, **row))
            continue
        current.domain = row["domain"]
        current.title_en = row.get("title_en")
        current.role_prompt = row["role_prompt"]
        current.goal = row["goal"]
        current.chunk_seeds = row["chunk_seeds"]
        current.goal_points = goal_points
        # Prompt templates change with the content work too. Skipping them makes a reseed look
        # successful while pick_prompt keeps serving the old sentences.
        current.prompts = row.get("prompts", [])
    session.commit()
