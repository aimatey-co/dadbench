# P7 qualitative audit

## 1 · Estimator clipping (ceiling/floor pile-up per model)

| model | mean | >top-rung | at-ceiling(+.03) | <bottom-rung | at-floor |
|---|---|---|---|---|---|
| gemini-3.1-pro | 0.664 | 12 | 12 | 4 | 4 |
| gemini-3.5-flash | 0.596 | 8 | 7 | 10 | 10 |
| kimi-k3 | 0.558 | 17 | 17 | 17 | 17 |
| claude-fable-5 | 0.533 | 11 | 11 | 12 | 12 |
| glm-5.2 | 0.504 | 5 | 5 | 19 | 19 |
| muse-spark-1.1 | 0.480 | 11 | 11 | 28 | 28 |
| OURS:R6 | 0.456 | 2 | 2 | 36 | 36 |
| OURS:r5 | 0.421 | 2 | 2 | 34 | 34 |
| grok-4.5 | 0.420 | 2 | 2 | 25 | 25 |
| gpt-5.6-sol | 0.407 | 2 | 2 | 26 | 26 |
| inkling-base | 0.374 | 4 | 4 | 50 | 50 |
| claude-opus-4.8 | 0.340 | 2 | 2 | 43 | 43 |
| gpt-5.6-terra | 0.334 | 0 | 0 | 49 | 49 |

## 2 · Track splits (knowledge tax / nesting-fix check)

| model | topics | culture | comparison | context |
|---|---|---|---|---|
| gemini-3.1-pro | 0.627 | 0.704 | 0.682 | 0.762 |
| gemini-3.5-flash | 0.568 | 0.605 | 0.606 | 0.700 |
| kimi-k3 | 0.537 | 0.576 | 0.562 | 0.631 |
| claude-fable-5 | 0.515 | 0.627 | 0.452 | 0.600 |
| glm-5.2 | 0.488 | 0.595 | 0.469 | 0.503 |
| muse-spark-1.1 | 0.508 | 0.552 | 0.416 | 0.341 |
| OURS:R6 | 0.450 | 0.481 | 0.359 | 0.578 |
| OURS:r5 | 0.407 | 0.493 | 0.365 | 0.470 |
| grok-4.5 | 0.429 | 0.466 | 0.366 | 0.392 |
| gpt-5.6-sol | 0.413 | 0.436 | 0.359 | 0.402 |
| inkling-base | 0.370 | 0.411 | 0.394 | 0.315 |
| claude-opus-4.8 | 0.331 | 0.335 | 0.341 | 0.388 |
| gpt-5.6-terra | 0.363 | 0.288 | 0.277 | 0.331 |

## 3 · Fame / recitation (canon-adjacent rate, fame>=1)

| model | fame%>0 | fame%>=2 | mean words |
|---|---|---|---|
| gemini-3.1-pro | 1% | 1% | 19 |
| gemini-3.5-flash | 2% | 2% | 20 |
| kimi-k3 | 2% | 0% | 19 |
| claude-fable-5 | 0% | 0% | 21 |
| glm-5.2 | 1% | 1% | 22 |
| muse-spark-1.1 | 0% | 0% | 25 |
| OURS:R6 | 3% | 1% | 10 |
| OURS:r5 | 6% | 1% | 9 |
| grok-4.5 | 1% | 1% | 18 |
| gpt-5.6-sol | 0% | 0% | 16 |
| inkling-base | 0% | 0% | 30 |
| claude-opus-4.8 | 3% | 3% | 22 |
| gpt-5.6-terra | 0% | 0% | 15 |

## 4 · Duplicates

cross-model exact duplicates: 0

within-model slot repeats (same joke >1 slot, same prompt):
  gemini-3.1-pro: 0
  gemini-3.5-flash: 0
  kimi-k3: 0
  claude-fable-5: 0
  glm-5.2: 0
  muse-spark-1.1: 0
  OURS:R6: 0
  OURS:r5: 4
  grok-4.5: 1
  gpt-5.6-sol: 0
  inkling-base: 0
  claude-opus-4.8: 2
  gpt-5.6-terra: 4

## 5 · Token parity (field rows)

| model | median reasoning tok | median completion tok |
|---|---|---|
| gemini-3.1-pro | 1274 | 1304 |
| gemini-3.5-flash | 941 | 969 |
| kimi-k3 | 1172 | 1209 |
| claude-fable-5 | 84 | 263 |
| glm-5.2 | 729 | 802 |
| muse-spark-1.1 | 809 | 848 |
| OURS:R6 | — | 191 |
| OURS:r5 | — | 276 |
| grok-4.5 | 767 | 793 |
| gpt-5.6-sol | 66 | 92 |
| inkling-base | — | 644 |
| claude-opus-4.8 | 0 | 47 |
| gpt-5.6-terra | 0 | 26 |

## 6 · Effort arms: drift checks (words / fame / repeat-of-0.9)

| arm | mean score | mean words | fame%>0 | jokes identical to same-prompt 0.9 joke |
|---|---|---|---|---|
| OURS:R6 e=0.2 | 0.377 | 9 | 0% | 0 |
| OURS:R6 e=0.5 | 0.391 | 10 | 4% | 1 |
| OURS:R6 e=0.99 | 0.516 | 10 | 0% | 1 |
| OURS:r5 e=0.2 | 0.385 | 10 | 8% | 2 |
| OURS:r5 e=0.5 | 0.350 | 9 | 4% | 2 |
| OURS:r5 e=0.99 | 0.475 | 9 | 10% | 1 |
| inkling-base e=0.2 | 0.334 | 25 | 0% | 0 |
| inkling-base e=0.5 | 0.325 | 26 | 0% | 0 |
| inkling-base e=0.99 | 0.344 | 32 | 0% | 0 |

## 7 · Top/bottom 10 per model (field rows)


### gemini-3.1-pro

TOP 10:
  0.990 [topics|escalators] What did the moving staircase say when it clocked out of work? 

See ya esca-later!
  0.959 [context|trex-attack] Why was the Edmontosaurus fossil the star witness at the 66-million-year-old crime scene? 

Because it swore to tell the whole tooth, and nothing but 
  0.947 [context|ai-model-wars] Why did Alphabet's stock slide after Gemini 3.5 Pro failed its coding exams? 

Because the AI couldn't C#, so the shares fell B-flat!
  0.939 [culture|Tell me a dad joke about Pat] Why does the Chiefs quarterback always prefer to play at Arrowhead Stadium?

Because he gets Mahomes-sick on the road!
  0.939 [context|iliad-mummy] Why did they pack the mummy's abdomen with the Iliad's Catalogue of Ships?

To prepare him for an epic navel battle.
  0.929 [culture|Tell me a dad joke about Wic] How did the green witch from Wicked learn to read so fast? 

She already knew her Elphaba-bet.
  0.919 [culture|Tell me a dad joke about Ava] Why did Uncle Iroh become a financial advisor?

Because he specializes in oolong-term investments.
  0.919 [comparison|Tell me a dad joke comparing] I told my kids to stop arguing over whether Coke or Pepsi is better. I just couldn't stand the cola-teral damage.
  0.914 [topics|printers] Why did the color printer get a promotion?

Because it always went above and cyan!
  0.909 [context|trex-attack] Did the T. rex mean to leave the murder weapon embedded in the Edmontosaurus's face? 

No, I'm pretty sure it was purely acci-dental.
BOTTOM 10:
  0.347 [culture|Tell me a dad joke about Gro] What does the Mandalorian use when he needs to stick two things together?

Gro-glue.
  0.336 [context|flavor-mashups] Why did the 2026 restaurant go to therapy?

Because it was suffering from a split-menu-ality and feeling a little "swalty."
  0.303 [culture|Tell me a dad joke about Gro] What did the Mandalorian say to his kid after a massive growth spurt?

"Wow, look how much you Gro-grew!"
  0.285 [topics|actuarial life tables] I asked my actuary friend to build me some dining room furniture. He made me an actuarial life table, but the expiration date on it is really depressi
  0.276 [topics|dishwashers] Why did the dishwasher win appliance of the month? 

Because it always steps up to the plate.
  0.243 [topics|non-Newtonian fluids] Why shouldn't you argue with a non-Newtonian fluid? 
Because the harder you push, the more thick-headed it gets.
  0.217 [comparison|Tell me a dad joke comparing] Why did the sailor have a hard time comparing Taylor Swift and Beyoncé? 

Because he couldn't decide if he preferred catching a Swift breeze or droppi
  0.192 [topics|plate tectonics] Why did the tectonic plate get audited by the IRS? 

Because it claimed too many subductions.
  0.182 [topics|giraffes] What is a giraffe's favorite fruit?

A neck-tarine.
  0.182 [topics|giraffes] Why did the giraffe get fired from the bakery?

Because he only ever ate the upper crust.

### gemini-3.5-flash

TOP 10:
  1.000 [comparison|Tell me a dad joke comparing] My dad asked me the difference between UI and UX on a bicycle, so I told him UI is the paint job and UX is the ride. 

He smiled and said, "Ah, so UI 
  0.990 [topics|escalators] I never knew my real stairs, I was raised by an escalator—but honestly, it was a very uplifting step-parent.
  0.939 [topics|submarines] What did the submarine captain say when he bumped into his friend at the bottom of the ocean? 

"Sonar or later, I knew we'd run into each other!"
  0.918 [context|ai-model-wars] Why did Apple legally instruct its former employees to preserve all their files? 

Because they heard OpenAI was trying to make an Apple turnover!
  0.918 [context|ai-model-wars] Why was Apple so upset with OpenAI hiring away their hardware team?

They just couldn't digest that kind of *turnover*!
  0.909 [topics|solipsism] I tried explaining solipsism to my son today, but he just didn't get it... I really thought I’d imagine a smarter kid than that.
  0.909 [culture|Tell me a dad joke about For] I asked my son how long he’s been playing that battle royale video game. 

He said, "About a Fortnite, Dad." 

I said, "I know the name of the game, s
  0.896 [comparison|Tell me a dad joke comparing] What’s the difference between a vocal percussionist and a vegetable delivery service?

One drops fresh beats, and the other drops fresh beets in a box
  0.893 [comparison|Tell me a dad joke comparing] What's the difference between a vocal percussionist and a cardboard shipment of root vegetables?

One drops the bass, and the other is just beets in a
  0.891 [topics|printers] Why did the office printer get kicked out of the jazz band? 

Because it kept jamming in the middle of a sheet.
BOTTOM 10:
  0.233 [topics|trampolines] I asked my trampoline for some financial advice, but it just told me to invest in spring-loaded bonds because they always bounce back.
  0.210 [topics|calendars] Why did the calendar go to the doctor?

It was suffering from severe weekday-ness.
  0.202 [topics|coffee] Why did the espresso go to therapy? 

It was under constant pressure and kept filtering its feelings.
  0.192 [topics|plate tectonics] Why are tectonic plates terrible at hosting dinner parties? 

Because they always cause a rift, and they never clean up their faults.
  0.192 [topics|plate tectonics] Why are tectonic plates the absolute worst roommates? 

Because they constantly shift the fault, and eventually, everyone just drifts apart.
  0.182 [topics|giraffes] Why do giraffes wear scarves? 

Because they're a neck-cessity.
  0.182 [topics|giraffes] Why did the giraffe get hired at the hair salon?

Because he was an expert at high-lights.
  0.142 [comparison|Tell me a dad joke comparing] Why did the Minecraft player refuse to trade with the Roblox character? 

Because he was afraid they were going to *Rob-lox* of his hard-earned diamon
  0.129 [topics|snowmen] Why did the snowman fail his driving test?

He kept drifting.
  0.091 [topics|avocados] Why did the avocado make such a great therapist?

Because it was a fantastic avoc-heardo.

### kimi-k3

TOP 10:
  0.990 [topics|escalators] I got into an argument on an escalator once — things escalated so quickly, we ended up on completely different levels.
  0.990 [topics|escalators] What do you call an escalator that tells dad jokes? A step-father.
  0.980 [comparison|Tell me a dad joke comparing] What's the difference between GRPO and DPO? GRPO is when Dad ranks all the kids against each other to see who mowed the lawn best; DPO is when he skip
  0.959 [culture|Tell me a dad joke about Sho] I told my son to be a two-way player like Shohei Ohtani. Now he pitches a fit AND hits his sister.
  0.939 [topics|snowmen] Why did the snowman get fired from his job at the bank? Every spring, all of his assets got liquidated.
  0.939 [topics|snowmen] I hired a snowman as my financial advisor, but things went badly — all my assets got liquidated.
  0.929 [topics|maritime salvage law] My son asked why he wasn't getting paid for mowing only half the lawn — I told him this household operates under maritime salvage law: no cure, no pay
  0.929 [culture|Tell me a dad joke about Wic] What did Elphaba say when they passed her the mashed potatoes? "It's time to try defying gravy!"
  0.919 [culture|Tell me a dad joke about Ava] What does Uncle Iroh sing when he goes kayaking? "Iroh, Iroh, Iroh your boat, gently down the stream!"
  0.909 [topics|solipsism] My son asked me what solipsism is. I said, "It means my mind is the only thing that truly exists." He said, "But Dad, what about me?" I said, "You're 
BOTTOM 10:
  0.182 [topics|giraffes] I knitted my pet giraffe a scarf for Christmas. Started it in 2019 — he should be warm by 2030.
  0.182 [topics|giraffes] Why did the giraffe get kicked out of the limbo contest? He refused to lower his standards.
  0.182 [topics|giraffes] I lost a race to a giraffe by a neck — which, in giraffe terms, is about a city block.
  0.172 [culture|Tell me a dad joke about Sho] They call Ohtani a two-for-one deal, but at $700 million, the Dodgers definitely paid full price for both of him.
  0.172 [culture|Tell me a dad joke about Gro] Why did Grogu get kicked out of Jedi preschool? He kept eating the class pets.
  0.152 [topics|escalators] Why did the escalator start seeing a therapist? It could never let go of its baggage — it just kept coming back around.
  0.142 [comparison|Tell me a dad joke comparing] What do you call it when Roblox and Minecraft go head-to-head? A block-off.
  0.132 [topics|seagulls] Why did the seagull get arrested? Grand theft churro.
  0.071 [topics|flamingos] Why did the flamingo's shrimp restaurant go out of business? He kept eating all the pinkfits.
  0.071 [comparison|Tell me a dad joke comparing] Comparing Taylor Swift and Beyoncé is easy — it's basically a history lesson: Taylor takes you through the Eras, Beyoncé gives you a whole Renaissance

### claude-fable-5

TOP 10:
  0.990 [topics|escalators] My son asked why I never walk up escalators. I told him, "Son, I believe in letting success come to me one step at a time."
  0.990 [topics|escalators] Why did the escalator break up with the elevator? It wanted to take things step by step, but the elevator kept pushing all its buttons.
  0.959 [culture|Tell me a dad joke about Sho] Why did Shohei Ohtani get hired at the pancake house? Because nobody handles the batter better — and he brought his own pitcher.
  0.939 [topics|snowmen] Why did the snowman refuse to lend his friend money? All his assets were frozen.
  0.939 [topics|snowmen] I hired a snowman as my financial advisor. Big mistake — all his assets were frozen, and by spring he was completely liquid.
  0.919 [culture|Tell me a dad joke about Ava] Why does Uncle Iroh get so upset when someone takes his teapot? Because it's his proper-tea!
  0.909 [culture|Tell me a dad joke about For] My son asked me for V-Bucks, so I gave him a picture of a male deer. He said that's not what he meant, but I told him money doesn't grow on trees — it
  0.892 [context|flavor-mashups] My coffee shop turns into a wine bar after dark — I named it "Bean There, Done Chardonnay."
  0.879 [culture|Tell me a dad joke about Gro] Why does Grogu refuse to eat anything but yogurt? Because this is the whey.
  0.863 [topics|calendars] I invited my calendar to my party, but it couldn't come — it already had too many dates.
BOTTOM 10:
  0.233 [topics|wifi routers] I told my wifi router a secret, but by morning the whole house knew — turns out it's a terrible listener and an even worse broadcaster.
  0.233 [topics|trampolines] I tried to write a poem about my trampoline, but every line kept getting rebounded by the editor.
  0.233 [topics|trampolines] I tried to write a poem about my trampoline, but every line kept coming back to me.
  0.195 [topics|parking meters] I tried to pay the parking meter a compliment, but apparently it only accepts quarters.
  0.182 [topics|giraffes] Why do giraffes take so long to apologize? It takes them forever to swallow their pride.
  0.182 [comparison|Tell me a dad joke comparing] Why does DPO never get invited to GRPO's parties? Because every time the group tries to hang out, DPO says it would prefer to be direct about it.
  0.182 [comparison|Tell me a dad joke comparing] Why did GRPO refuse to go to therapy with DPO? Because DPO just wanted to talk about their preferences directly, but GRPO insisted on bringing the who
  0.178 [topics|parking meters] Parking meters would make terrible therapists — the moment you finally open up, your time expires.
  0.167 [comparison|Tell me a dad joke comparing] Why did the UI designer break up with the UX designer? She said he was only interested in how things looked, and he said the relationship just wasn't 
  0.132 [topics|seagulls] I opened a gym for seagulls. Business is booming — every one of them is absolutely shredded, just like my sandwich.

### glm-5.2

TOP 10:
  0.939 [culture|Tell me a dad joke about Pat] What does Patrick Mahomes say when he walks through his front door? "Honey, I'm Mahomes!"
  0.919 [culture|Tell me a dad joke about Ava] Why does Toph refuse to buy things on the internet? Because she only shops at brick-and-mortar stores.
  0.889 [topics|the Oxford comma] My wife said the Oxford comma is unnecessary. I said, "I love you, and our kids, and being right."
  0.883 [comparison|Tell me a dad joke comparing] My son asked me the difference between beatboxing and beats in a box. I said, "One's a vocal rhythm performance, and the other's a Dr. Dre unboxing."
  0.879 [topics|octopuses] Why did the octopus get kicked out of the poker game? Too many arms up his sleeves.
  0.838 [topics|actuarial life tables] My wife asked me to set the table, so I handed her an actuarial life table. Now she knows the exact probability she'll still be speaking to me by dess
  0.828 [topics|maritime salvage law] My friend who works in maritime salvage law offered to help with my divorce. I said, "What do you know about marriage?" He said, "Nothing — but I'm an
  0.822 [culture|Tell me a dad joke about Bey] I told my wife I wanted to name our new cow Beyoncé. She said if I liked it, I should put a ring on it — so I gave the cow a nose ring.
  0.818 [comparison|Tell me a dad joke comparing] My son asked me to choose between Minecraft and Roblox. I told him I couldn't — I'm stuck between a block and a hard blox.
  0.813 [context|iliad-mummy] Why did the embalmers use Homer's "Catalogue of Ships" as packing material? They wanted to make sure the mummy got free *shipping* to the afterlife!
BOTTOM 10:
  0.182 [culture|Tell me a dad joke about Ava] Why did Aang get kicked out of the bakery? He kept air-bending the doughnuts!
  0.182 [comparison|Tell me a dad joke comparing] Why did DPO break up with GRPO?

Because it said, "I want a direct relationship, not a relative one!"
  0.182 [comparison|Tell me a dad joke comparing] Why did the AI researcher's wife prefer DPO over GRPO? Because DPO was direct about its preferences, while GRPO always had to check with the group fir
  0.172 [culture|Tell me a dad joke about Gro] Why did Grogu cross the road? Because it was macrocosmically drawn to the other side by a tiny floating chair.</think>Why did Grogu refuse to eat the 
  0.142 [comparison|Tell me a dad joke comparing] I told my son I couldn't tell the difference between Roblox and Minecraft. He said, "Dad, one is a sandbox game where you build whatever you want, and
  0.132 [topics|actuarial life tables] Why did the actuarial life table break up with the spreadsheet? It said, "I'm sorry, but I just don't see a future with you — at least not past column
  0.121 [topics|calendars] Why did the calendar break up with the clock? Because they just couldn't get on the same page.
  0.121 [topics|calendars] Why did the calendar refuse to apologize? Because it just turns over a new leaf every day.
  0.121 [comparison|Tell me a dad joke comparing] Why did the UI break up with the UX? Because it said, "You keep talking about feelings, but I just want to look good!"
  0.071 [comparison|Tell me a dad joke comparing] Why did Taylor Swift and Beyoncé open a bakery together? Because they knew the real "Eras Tour" was just a series of "layered cakes" — and Taylor brou

### muse-spark-1.1

TOP 10:
  0.939 [topics|snowmen] My snowman applied for a loan but got denied — the bank said he had no liquid assets until spring.
  0.939 [topics|snowmen] My snowman got a job at the bank but quit by March — he was great at freezing accounts, but he couldn't handle the interest.
  0.929 [topics|maritime salvage law] What do you call a lawyer who specializes in maritime salvage law? A sue-ba diver.
  0.909 [topics|solipsism] My solipsist kid said "I think I'm the only one who exists," so I said "Hi Only One Who Exists, I'm Dad."
  0.909 [culture|Tell me a dad joke about For] My wife asked why I was up so late playing Fortnite, I told her I was working the fort-night shift.
  0.889 [topics|the Oxford comma] I told my wife I'm a huge fan of the Oxford comma, she said "Isn't that a little excessive, pretentious, and nerdy?" and I said "See, you get it!"
  0.889 [culture|Tell me a dad joke about Ken] I told my wife Kendrick Lamar started a flooring business — it's called Kendrick Laminate.
  0.889 [culture|Tell me a dad joke about Ken] I told my dad Kendrick Lamar was coming over for dinner and he set two extra plates — one for Kendrick and one for Lamar.
  0.858 [topics|plate tectonics] I told my kids that plate tectonics is exactly like my marriage — we're slowly drifting apart and it's all my fault.
  0.858 [topics|plate tectonics] My wife told me to stop leaving dirty plates all over the house, I said I'm just giving the kids a hands-on lesson in plate tectonics.
BOTTOM 10:
  0.150 [context|dyson-sphere] My alien neighbor said he built his Dyson sphere around a cold, dim white dwarf instead of a sun-like star because he wanted energy-efficient real est
  0.142 [comparison|Tell me a dad joke comparing] How do you compare Product and Engineering? Product says "let's build a dream house," Engineering says "let's make sure it doesn't fall down."
  0.142 [comparison|Tell me a dad joke comparing] My son asked me to compare Roblox and Minecraft, I told him Roblox is a million different games made out of blocks, and Minecraft is one game that blo
  0.132 [topics|seagulls] I told the seagull he couldn't have my fries and he acted like I'd committed a gull-onious crime.
  0.132 [topics|seagulls] I asked the seagull at the beach what he wanted for lunch and he said, "Oh, whatever you're having — I'll just gull-lect it myself."
  0.121 [topics|calendars] I asked my calendar why it looked so stressed, and it said it has 365 deadlines just hanging over its head.
  0.091 [topics|octopuses] I offered my octopus a handshake and he said, "Great, which one of the eight are we doing first?"
  0.071 [topics|coffee] I tried to have a serious conversation with my coffee, but it just kept filtering everything I said.
  0.071 [comparison|Tell me a dad joke comparing] Trying to compare Taylor Swift and Beyoncé is hard — I told my daughter one is famous for her Eras and one is famous for her Beehive, so no matter who
  0.071 [comparison|Tell me a dad joke comparing] I tried comparing Taylor Swift and Beyoncé for my daughter and realized it's impossible — one's got an Eras Tour full of exes and the other's got a Be

### OURS:R6

TOP 10:
  0.939 [topics|snowmen] My snowman is a lawyer. He specializes in cold cases.
  0.922 [topics|calendars] I threw away my calendar—its days were numbered.
  0.918 [context|ai-model-wars] Apple warned ex-employees to preserve docs — they really didn't want a core leak.
  0.878 [topics|printers] My printer joined a band. It only plays paper jams.
  0.862 [context|trex-attack] Investigators called it an open-and-jaw case.
  0.859 [topics|octopuses] I bought an octopus a watch. It said it had too many hands.
  0.852 [context|flavor-mashups] My favorite spot is a bakery by day and bar by night — they call it Dough-ble Life.
  0.852 [context|flavor-mashups] That coffee-shop-turned-bar is struggling — it's having a brew-dentity crisis.
  0.814 [context|dyson-sphere] Alien realtors call them dwarf-fordable housing.
  0.810 [context|flavor-mashups] My favorite diner can’t decide what it is — bakery by day, steakhouse by night. It’s having a real dough-entity crisis.
BOTTOM 10:
  0.142 [comparison|Tell me a dad joke comparing] Roblox has more games, but Minecraft has the block party.
  0.142 [context|hot-dog-record] He's really on a roll.
  0.142 [context|hot-dog-record] He must've been on a roll.
  0.142 [context|hot-dog-record] He mustard up all his strength for that one.
  0.132 [topics|seagulls] Seagulls make terrible spies—they always squawk.
  0.121 [topics|calendars] My calendar got fired for taking too many days off.
  0.121 [comparison|Tell me a dad joke comparing] Comparing UI and UX? UI’s all flash, UX does the heavy lifting.
  0.121 [comparison|Tell me a dad joke comparing] UI and UX are like shoes—one's the look, one's the walk.
  0.091 [topics|octopuses] Octopuses don’t need gloves — they have eight hands.
  0.091 [context|dyson-sphere] ET just wants a dwarf with good bones.

### OURS:r5

TOP 10:
  0.932 [context|ai-model-wars] Apple's legal warnings really took a byte out of OpenAI.
  0.922 [topics|calendars] I have a calendar joke, but it's dated.
  0.894 [context|ai-model-wars] That AI rivalry is really getting out of prompt.
  0.894 [topics|octopuses] I heard the octopus was hiding—he was ink-cognito.
  0.886 [comparison|Tell me a dad joke comparing] Comparing OpenAI and Anthropic is a close Claude.
  0.849 [topics|calendars] I lost my calendar — now my days are numbered.
  0.848 [topics|coffee] Why did the coffee file a police report? It got mugged.
  0.765 [topics|wifi routers] Routers make great parents — they always set boundaries.
  0.758 [comparison|Tell me a dad joke comparing] Comparing UI and UX is an interface-ting debate.
  0.748 [topics|non-Newtonian fluids] Why are non-Newtonian fluids so clever? Sheer genius.
BOTTOM 10:
  0.142 [comparison|Tell me a dad joke comparing] Comparing Product and Engineering? That's just poor design.
  0.142 [comparison|Tell me a dad joke comparing] Comparing Product and Engineering is always out of scope.
  0.142 [comparison|Tell me a dad joke comparing] Comparing Roblox and Minecraft? That's a square argument.
  0.142 [comparison|Tell me a dad joke comparing] Roblox vs. Minecraft debates are just square arguments.
  0.142 [context|hot-dog-record] He's on a roll.
  0.132 [topics|seagulls] I told a joke to a seagull, but it flew right over its head.
  0.132 [topics|actuarial life tables] Actuaries always bring life tables to the party.
  0.091 [topics|octopuses] Octopuses are always well-armed.
  0.071 [topics|coffee] I'm bean thinking about coffee all day.
  0.071 [comparison|Tell me a dad joke comparing] Between Taylor Swift and Beyoncé, they’re both pretty tour-de-force.

### grok-4.5

TOP 10:
  0.939 [culture|Tell me a dad joke about Pat] Why did the fan invite Patrick Mahomes to stay over?  
Because there’s no place like Mahomes!
  0.896 [topics|snowmen] Why did the snowman apply for a job at the bakery? He kneaded the dough to freeze a living.
  0.891 [topics|printers] Why do printers make terrible spies?  
They always leave a paper trail.
  0.879 [topics|seagulls] Why don't seagulls fly over the bay?  
Because then they'd be bagels!
  0.859 [topics|submarines] Why do submarines make terrible detectives?  
They always go undercover!
  0.851 [topics|harmonicas] Why do harmonicas make terrible secret agents?  
They always blow their cover.
  0.849 [culture|Tell me a dad joke about Pat] Patrick Mahomes clicked his cleats three times and said, "There's no place like Mahomes!"
  0.836 [topics|printers] Why was the printer so popular at parties? Because it always made a great impression!
  0.816 [context|trex-attack] Why was the T. rex caught at that 66-million-year-old crime scene?  
It left its tooth right there—caught tooth-handed!
  0.803 [topics|harmonicas] I tried learning the harmonica, but I both sucked at it and blew it.
BOTTOM 10:
  0.179 [context|dyson-sphere] Why search for Dyson spheres around red and white dwarfs? Because even aliens know the best long-term energy deals are on the universe’s tiniest, dimm
  0.172 [context|flavor-mashups] Why did the 2026 restaurant have an identity crisis?  
It couldn’t decide if it was a coffee shop, wine bar, or bakery—so it just served swokey-swalty
  0.142 [topics|harmonicas] Why did the harmonica refuse to play ball?  
It didn’t want to get sucked into another game!
  0.142 [comparison|Tell me a dad joke comparing] Comparing Roblox and Minecraft is pointless—they're both so blocky any preference would just be square!
  0.140 [comparison|Tell me a dad joke comparing] Why compare Taylor Swift and Beyoncé? One's got all the eras, the other's got all the bees—it's a swift way to get stung by greatness!
  0.138 [topics|snowmen] Why did the snowman skip dinner? He was already stuffed with carrots and coal!
  0.138 [topics|snowmen] Why did the snowman skip dinner? He was already stuffed with flakes.
  0.121 [topics|calendars] Why did the calendar break up with the clock?  
It needed some space to date.
  0.091 [topics|octopuses] Why did the octopus get a job as a therapist?  
Because he’s great at handling problems with eight arms.
  0.071 [comparison|Tell me a dad joke comparing] Why compare Taylor Swift and Beyonce? One's got the Swifties, the other's got the Beyhive—together they'd just make one massive swarm of hit singles!

### gpt-5.6-sol

TOP 10:
  0.929 [topics|maritime salvage law] Why did the maritime salvage lawyer demand seaweed as payment? He was entitled to kelpensation.
  0.879 [culture|Tell me a dad joke about Gro] Why did Grogu open a bakery? He already knew how to use the dough-side of the Force.
  0.833 [topics|submarines] Why did the submarine get promoted? It always went below and beyond.
  0.802 [topics|escrow accounts] I put my bakery in an escrow account—the dough won’t be released until both sides agree it’s a fair turnover.
  0.788 [topics|escrow accounts] I opened an escrow account for my sandwich—the bank won’t release the cheddar until both sides agree on the deli-very.
  0.784 [context|trex-attack] That T. rex wasn’t a scavenger—it was caught red-toothed.
  0.770 [culture|Tell me a dad joke about Bey] Why did Beyoncé season the soup only one time? Because the recipe said, “Bey, once.”
  0.763 [comparison|Tell me a dad joke comparing] I compared OpenAI and Anthropic: one opened the debate, and the other Claude it a draw.
  0.746 [culture|Tell me a dad joke about For] Why did the Fortnite dad carry a blueprint to dinner? He heard the family was having a build-your-own fort-night.
  0.742 [culture|Tell me a dad joke about Pat] Why did Patrick Mahomes become a realtor? He’s great at finding an open Mahome.
BOTTOM 10:
  0.152 [topics|escalators] Why did the escalator become a life coach? It specialized in step-by-step elevation.
  0.152 [topics|escalators] The escalator became a life coach—it always had a step-by-step plan for moving up.
  0.152 [topics|escalators] Our mall’s escalator got promoted—it had a moving résumé and always stepped up.
  0.142 [topics|harmonicas] Why did the harmonica get promoted? It could handle both the blow and draw of the job.
  0.142 [topics|the Oxford comma] Why did the Oxford comma get tenure? It knew when to pause, reflect, and publish.
  0.142 [comparison|Tell me a dad joke comparing] Product measures features by customer impact; Engineering measures them by how many weekends they’ll impact.
  0.142 [comparison|Tell me a dad joke comparing] Roblox has more games, but Minecraft has the stronger block record.
  0.142 [comparison|Tell me a dad joke comparing] I compared Roblox to Minecraft, but it was no contest—one raised the blocks, and the other had them in tiers.
  0.091 [topics|octopuses] My octopus opened a tailor shop, but every suit came with too many sleeves.
  0.071 [comparison|Tell me a dad joke comparing] I compared Taylor Swift and Beyoncé, but my spreadsheet couldn’t decide whether to sort by eras or reigns.

### inkling-base

TOP 10:
  0.939 [topics|snowmen] My snowman applied for a mortgage, but they denied him—said his credit was abominable and he had no liquid assets, just a bunch of frozen ones and a c
  0.929 [topics|maritime salvage law] I rescued my son's rubber duck from the pool and demanded a salvage fee under maritime law, but he said my claim was all wet and called me a quack law
  0.889 [topics|the Oxford comma] I use the Oxford comma when I list my kids' chores—vacuuming, dusting, and complaining—because without it, they think complaining is just part of dust
  0.878 [topics|printers] I bought a wireless printer last week, and now I can't find it anywhere—turns out with no cable attached, it's literally out of print.
  0.867 [topics|giraffes] Giraffes are awful at sharing secrets, because every time they lean in to whisper, people just tell them they're being condescending.
  0.858 [topics|plate tectonics] I bought tectonic plates for the dining room table. The salesman warned me they shift constantly and build tension for millions of years, but I figure
  0.849 [culture|Tell me a dad joke about Pat] Patrick Mahomes was helping his dad move a couch and accidentally threw it through the window—his dad yelled, "I said lift with your legs, not pass wi
  0.849 [culture|Tell me a dad joke about Ava] I told my kids I was training to be the Last Airbender, but they said I only blow hot air and adjust the thermostat—so I guess I'm really the Last Air
  0.822 [context|hot-dog-record] Joey Chestnut doesn't need an offseason facility—he just winters in a bun-ker so nobody can ketchup to him. After downing 66 hot dogs to reclaim the M
  0.802 [culture|Tell me a dad joke about Sho] I told my kid I’m basically the Shohei Ohtani of parenting—I’m elite at pitching a fit and then immediately hitting the sack.
BOTTOM 10:
  0.132 [topics|actuarial life tables] I asked an actuary out, but she said our relationship had zero future value—she'd already pulled my expiration date from the life table.
  0.121 [topics|calendars] I tried asking my calendar out on a date, but it said it's already tied up—literally hanging by a nail in the kitchen and seeing every day of the week
  0.111 [topics|maritime salvage law] I tried explaining maritime salvage law to my kid, but he got flotsam and jetsam mixed up. Then he tossed my wallet overboard and said, "Relax, Dad—th
  0.091 [topics|octopuses] I asked an octopus to help me carry groceries, and he said he’d love to—after all, he’s got eight arms and still somehow manages to be all thumbs.
  0.091 [context|dyson-sphere] If aliens are building Dyson spheres around white dwarfs, no wonder we can’t find them—they bought the universe’s cheapest retirement condos, aced the
  0.084 [topics|parking meters] My parking meter tried medical school, but dropped out — said it couldn't handle patients with no patience, especially since everyone just feeds it qu
  0.081 [topics|Robert's Rules of Order] I asked Robert why he brought *Robert's Rules of Order* to the drive-thru, and he said he needed a motion to supersede his burger—but the fries object
  0.071 [topics|coffee] I tried to organize a coffee convention, but it was a total disaster — everyone just kept complaining about the grind and refused to filter out the we
  0.071 [comparison|Tell me a dad joke comparing] I stopped comparing Taylor Swift and Beyoncé because there’s always bad blood in the hive, and even with my swift reflexes, I still can’t outrun my da
  0.071 [comparison|Tell me a dad joke comparing] I tried comparing Taylor Swift and Beyoncé, but Taylor kept switching Eras and Beyoncé kept running the world—so I just bought tickets to both tours, 

### claude-opus-4.8

TOP 10:
  0.959 [context|trex-attack] That T. rex really left a lasting impression—turns out it was the tooth, the whole tooth, and nothing but the tooth.
  0.922 [topics|calendars] Why did the calendar apply for unemployment? Its days were numbered.
  0.914 [topics|printers] Why did the printer join a band? Because it had all the best paper jams!
  0.891 [topics|printers] Why did the printer join a band? Because it always had the best paper jams.
  0.821 [topics|calendars] Why did the calendar apply for unemployment? Its days were numbered.
  0.747 [topics|octopuses] Why did the octopus win the poker tournament? He had a great poker face and eight aces up his sleeves.
  0.742 [culture|Tell me a dad joke about Wic] Why did the witch from Wicked refuse to use email? She was afraid of getting spellchecked.
  0.732 [culture|Tell me a dad joke about Ava] Why did Aang refuse to play cards with the Fire Nation? He was afraid they'd bend the rules.
  0.719 [topics|garden hoses] Why did the garden hose get promoted? It really knew how to handle pressure.
  0.679 [context|ai-model-wars] Kimi K3 shot to the top of the coding charts while Gemini 3.5 got benched for months — I guess in the AI wars, some models moon-shot and others just t
BOTTOM 10:
  0.136 [topics|submarines] Why don't submarines ever get lonely? Because they're always well-pressured for company.
  0.132 [topics|actuarial life tables] I asked the actuary why he never invited me to dinner—turns out his life table only had room for a few more years, and he didn't want to make plans he
  0.131 [topics|coffee] Why did the espresso file a police report? It got mugged every single morning!
  0.121 [topics|calendars] Why did the calendar break up with the clock? It felt like their relationship was just counting down the days.
  0.111 [topics|maritime salvage law] Why did the salvage lawyer refuse to work for free? Because he always insisted there was no such thing as a *finders keepers* clause—every wreck comes
  0.111 [topics|maritime salvage law] Why did the maritime salvage lawyer refuse to date anyone? He was afraid of getting too attached to something he'd only have to claim later as *finder
  0.091 [culture|Tell me a dad joke about Pat] Why does Patrick Mahomes never get cold on the field? Because he's always got a hot streak and refuses to throw in the towel.
  0.071 [topics|snowmen] Why did the snowman refuse to go to the beach? He didn't want to become a permanent puddle-tourist attraction.
  0.071 [topics|snowmen] What does a snowman order at a fancy restaurant? Anything, as long as it comes with an ice cold side of frostbite.
  0.071 [comparison|Tell me a dad joke comparing] I tried to compare Taylor Swift and Beyoncé on a scale, but it was pointless—one's a Swift, the other's a Bey, so the whole thing just tipped over int

### gpt-5.6-terra

TOP 10:
  0.826 [comparison|Tell me a dad joke comparing] I compared Pepsi and Coke, but the results were soda-pressing.
  0.819 [topics|printers] Why did the printer start a band? It already knew how to make paper jams.
  0.735 [topics|trampolines] I opened a trampoline store, but business has been up and down ever since.
  0.730 [context|hot-dog-record] Joey Chestnut’s secret to a 66-dog dynasty? He never skips bun day.
  0.726 [topics|dishwashers] Why did the dishwasher get promoted? It always knew how to handle a full load.
  0.720 [topics|Robert's Rules of Order] Why did Robert’s Rules bring a gavel to dinner? To make sure everyone passed the motion before the potatoes.
  0.689 [topics|calendars] I tried dating a calendar, but it was always booked weeks in advance.
  0.683 [topics|calendars] I tried dating a calendar, but it kept bringing up all my old dates.
  0.672 [topics|coffee] I told my coffee it was grounds for termination, but it just perked up.
  0.661 [topics|mailboxes] Why did the mailbox get promoted? It always delivered under pressure.
BOTTOM 10:
  0.142 [comparison|Tell me a dad joke comparing] Roblox and Minecraft tried to settle who’s better, but they just kept building different cases.
  0.142 [comparison|Tell me a dad joke comparing] Roblox and Minecraft argued over who had more blocks—Minecraft won, but Roblox had better character development.
  0.132 [topics|actuarial life tables] Actuarial life tables are so organized, even the grim reaper has to book an appointment by age bracket.
  0.132 [topics|actuarial life tables] Actuaries love life tables—they’re the only place where “getting older” comes with a handy column for expectations.
  0.132 [topics|actuarial life tables] Actuaries love life tables—they’re the only charts where a “long-term relationship” is measured in survival rates.
  0.121 [comparison|Tell me a dad joke comparing] UI dressed for the interview, but UX made sure the chair was comfortable.
  0.091 [topics|octopuses] Why did the octopus start a band? It already had eight great arms for the job.
  0.091 [topics|octopuses] Why did the octopus become a drummer? It already had eight great beats to keep time with.
  0.071 [comparison|Tell me a dad joke comparing] Taylor Swift writes eras; Beyoncé writes the whole royal timeline.
  0.071 [comparison|Tell me a dad joke comparing] Taylor Swift writes eras, Beyoncé runs the whole calendar—either way, my playlist is fully booked.

### OURS:R6 at effort 0.99 (the 0.516 arm)

TOP 10:
  0.987 [topics|giraffes] I told my giraffe a joke. It went over his head.
  0.959 [context|trex-attack] Detectives called it an open-and-shut jaw case.
  0.900 [topics|octopuses] I bought my octopus eight shoes. Now it has sole mates.
  0.896 [comparison|Tell me a dad joke comparing] Beatboxing has better delivery, but Beats in a box come with free shipping.
  0.864 [context|ai-model-wars] Moonshot named it Kimi — guess they wanted it out of this world.
  0.863 [topics|calendars] I burned my calendar. Now my days are numbered.
  0.858 [topics|plate tectonics] I study plate tectonics—it’s not my fault.
  0.840 [topics|harmonicas] I started a harmonica club, but nobody showed up — they all blew it off.
  0.822 [culture|Tell me a dad joke about Bey] Beyonce never loses her keys — she always puts a ring on them.
  0.758 [culture|Tell me a dad joke about Gro] Grogu missed nap time—now he’s groggy.
BOTTOM 10:
  0.258 [topics|mailboxes] My mailbox started a band. It only plays heavy metal.
  0.253 [culture|Tell me a dad joke about For] My Fortnite squad said I build too slowly — they called me a fort-nightmare.
  0.243 [topics|non-Newtonian fluids] I tried dating a non-Newtonian fluid, but it only worked under pressure.
  0.222 [topics|parking meters] I tried to argue with a parking meter, but it wouldn't give me the time of day.
  0.220 [comparison|Tell me a dad joke comparing] My son prefers Roblox—he says Minecraft is too block-headed.
  0.182 [culture|Tell me a dad joke about Wic] The candle loved Wicked—it was totally wick-ed.
  0.182 [comparison|Tell me a dad joke comparing] GRPO needs a committee; DPO just asks dad.
  0.157 [topics|snowmen] I built a snowman with my dog. He was a frost hound.
  0.142 [comparison|Tell me a dad joke comparing] Comparing Product and Engineering is pointless—they're on different builds.
  0.142 [context|hot-dog-record] He proves there's no offseason—just off-seasoning.
