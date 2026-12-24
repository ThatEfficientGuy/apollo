Ready parts for FreeCAD (freecad.py), in millimeters. W D H are the width, the
depth and the height, with the sizes they have when none is said; T is the wall.
N is how many: "a rack with 5 hooks"; "times N 40 0 0" makes N in a row, 40 apart,
around the place. "+" adds a solid, "-" cuts one away after all is added. Sizes: box wide deep high;
cylinder, cone, tube wide high; at: the middle of its foot. turn: around that point.

## phone stand, phone holder, stand for my phone, support de téléphone, porte téléphone, tablet stand
W 75 D 85 H 95 T 5
+ box W D T at 0 D/2-20 0
+ box W T H at 0 4 1 turn x -20
+ box W T 17 at 0 -15 0
- box 18 24 30 at 0 -12 T
round 1

## wall hook, coat hook, hook, crochet, patère, porte manteau
W 26 D 42 H 65 T 6
+ box W T H at 0 0 0
+ box W D T at 0 -D/2 8
+ box W T 24 at 0 -D+T/2 8
- cylinder 4.5 20 at 0 10 H-10 turn x 90
- cylinder 4.5 20 at 0 10 24 turn x 90
round 1.5

## box with a lid, box with lid, lidded box, box and a lid, boîte avec couvercle, boîte avec un couvercle
W 80 D 60 H 40 T 2
+ box W D H at 0 0 0
- box W-2*T D-2*T H at 0 0 T
+ box W D T at W+12 0 0
+ box W-2*T-0.4 D-2*T-0.4 T+3 at W+12 0 0
- box W-4*T-0.4 D-4*T-0.4 H at W+12 0 T

## l shape, l profile, l, forme en l, cornière, l bracket, angle bracket, corner bracket, bracket, équerre
W 30 D 40 H 40 T 4
+ box W D T at 0 0 0
+ box W T H at 0 D/2-T/2 0
+ ramp D-T 4 H-T at 0 -T/2 T turn z -90
- cylinder 4.5 20 at -W/4 -D/4 -5
- cylinder 4.5 20 at W/4 -D/4 -5
- cylinder 4.5 20 at -W/4 D/2+5 H*0.7 turn x 90
- cylinder 4.5 20 at W/4 D/2+5 H*0.7 turn x 90

## pen holder, pencil holder, pen cup, pot à crayons, porte crayons
W 75 D 75 H 100 T 3
+ cylinder W H at 0 0 0
- cylinder W-2*T H at 0 0 T
round 1

## coaster, dessous de verre, sous-verre
W 95 D 95 H 6 T 3
+ cylinder W H at 0 0 0
- cylinder W-2*T H at 0 0 T

## washer, rondelle
W 20 D 20 H 2 T 5
+ cylinder W H at 0 0 0
- cylinder W-2*T H*3 at 0 0 -H

## spacer, standoff, entretoise
W 10 D 10 H 15 T 2.8
+ cylinder W H at 0 0 0
- cylinder W-2*T H*3 at 0 0 -H

## knob, bouton de réglage, bouton
W 35 D 35 H 18 T 6
+ cylinder W H at 0 0 0
- cylinder T H*0.7 at 0 0 -0.01
- box 2 W/3 2 at 0 -W/3 H-1
round 1

## cable clip, cable holder, attache câble, attache-câble
W 24 D 12 H 16 T 6
+ box W D 4 at 0 0 0
+ cylinder 14 D at 0 D/2 10 turn x 90
- cylinder T D*3 at 0 D 10 turn x 90
- box T*0.75 D*3 20 at 0 0 11
- cylinder 3.4 20 at W/2-3 0 -5
- cylinder 3.4 20 at -W/2+3 0 -5

## key ring tag, keychain, key chain, name tag, tag, porte-clés, porte clés, étiquette
W 55 D 22 H 3 T 5
+ box W D H at 0 0 0
- cylinder T H*3 at -W/2+7 0 -H
round 4 vertical

## drawer handle, handle, door handle, poignée
W 110 D 32 H 12 T 12
+ box W T H at 0 -D 0
+ box T D H at -W/2+T/2 -D/2-T/2 0
+ box T D H at W/2-T/2 -D/2-T/2 0
- cylinder 3.4 20 at -W/2+T/2 5-T/2 H/2 turn x 90
- cylinder 3.4 20 at W/2-T/2 5-T/2 H/2 turn x 90
round 2

## door stop, doorstop, door wedge, cale porte, cale-porte, butée de porte
W 110 D 35 H 30 T 0
+ ramp W D H at 0 0 0

## mug, cup, coffee cup, coffee mug, tasse
W 80 D 80 H 95 T 4
+ cylinder W H at 0 0 0
+ torus H*0.6 H*0.1 at W/2 0 H/2 turn x 90
- cylinder W-2*T H at 0 0 T

## plant pot, flower pot, pot, planter, pot de fleurs, pot à plante
W 110 D 110 H 95 T 3
+ cone W*0.75 H top W at 0 0 0
- cone W*0.75-2*T H top W-2*T at 0 0 T
- cylinder 10 20 at 0 0 -5

## vase, vase à fleurs
W 90 D 90 H 160 T 3
+ cone W*0.6 H*0.55 top W at 0 0 0
+ cone W H*0.45 top W*0.5 at 0 0 H*0.55
- cone W*0.6-2*T H*0.55 top W-2*T at 0 0 T
- cone W-2*T H*0.45+0.1 top W*0.5-2*T at 0 0 H*0.55+T-0.1

## tray, plateau, organizer, desk organizer, organiseur, vide poche
W 160 D 100 H 25 T 2.5
+ box W D H at 0 0 0
- box W/2-1.5*T D-2*T H at -W/4+T/4 0 T
- box W/2-1.5*T D/2-1.5*T H at W/4-T/4 D/4-T/4 T
- box W/2-1.5*T D/2-1.5*T H at W/4-T/4 -D/4+T/4 T

## funnel, entonnoir
W 90 D 90 H 100 T 2
+ cone 14 H*0.55 top W at 0 0 H*0.45
+ cone 10 H*0.45+0.1 top 14 at 0 0 0
- cone 14-2*T H*0.55 top W-2*T at 0 0 H*0.45+0.01
- cone 10-2*T H*0.45+0.2 top 14-2*T at 0 0 -0.05

## headphone stand, headphones stand, headset stand, support de casque, porte casque
W 100 D 110 H 250 T 12
+ box W D 8 at 0 0 0
+ box 30 T H at 0 D/2-T/2-6 0
+ box 45 75 T at 0 D/2-44 H-T
+ box 45 6 T+8 at 0 D/2-79 H-T
+ ramp 40 T 60 at 0 D/2-T-26 8 turn z -90
round 2

## soap dish, porte savon, porte-savon
W 110 D 75 H 22 T 3
+ box W D H at 0 0 0
- box W-2*T D-2*T H at 0 0 T+1
- box 4 D*0.65 20 at -W/4 0 -5
- box 4 D*0.65 20 at 0 0 -5
- box 4 D*0.65 20 at W/4 0 -5
round 1

## book end, bookend, serre-livre, serre-livres, serre livres
W 100 D 110 H 140 T 5
+ box W D T at 0 0 0
+ box W T H at 0 0 0
+ ramp D/2-2 T H*0.6 at 0 D/4+1 T turn z 90
round 1

## headphone hook, bag hook, desk hook, crochet de bureau, crochet de table
W 25 D 60 H 60 T 6
+ box W D T at 0 0 H-T
+ box W T H at 0 -D/2+T/2 0
+ box W D/2 T at 0 -D/4 H-T-32
+ box W D*0.7 T at 0 -D*0.15 0
+ box W T 20 at 0 D*0.2-T/2 0
round 1

## shelf, étagère, wall shelf
W 200 D 90 H 80 T 6
+ box W D T at 0 0 0
+ box W T H at 0 D/2-T/2 -H+T
+ ramp D-T T H-T at -W/2+T/2 -T/2 0 turn z -90 flip
+ ramp D-T T H-T at W/2-T/2 -T/2 0 turn z -90 flip
- cylinder 4.5 30 at -W/3 D/2+10 -H/2 turn x 90
- cylinder 4.5 30 at W/3 D/2+10 -H/2 turn x 90

## dice, die, dé
W 20 D 20 H 20 T 4
+ box W W W at 0 0 0
- sphere T at 0 0 W-T/2
- sphere T at -W/4 -W/4 -T/2
- sphere T at -W/4 0 -T/2
- sphere T at -W/4 W/4 -T/2
- sphere T at W/4 -W/4 -T/2
- sphere T at W/4 0 -T/2
- sphere T at W/4 W/4 -T/2
- sphere T at -W/4 -W/2 W/4-T/2
- sphere T at W/4 -W/2 W*0.75-T/2
- sphere T at -W/4 W/2 W/4-T/2
- sphere T at W/4 W/2 W*0.75-T/2
- sphere T at -W/4 W/2 W*0.75-T/2
- sphere T at W/4 W/2 W/4-T/2
- sphere T at 0 W/2 W/2-T/2
- sphere T at W/2 -W/4 W/4-T/2
- sphere T at W/2 0 W/2-T/2
- sphere T at W/2 W/4 W*0.75-T/2
- sphere T at -W/2 -W/4 W/4-T/2
- sphere T at -W/2 -W/4 W*0.75-T/2
- sphere T at -W/2 W/4 W/4-T/2
- sphere T at -W/2 W/4 W*0.75-T/2
round 1.5

## hook rail, hook rack, coat rack, rack, rack with hooks, hooks, key rack, key holder, porte-clés mural, porte manteaux, rangée de crochets
N 3 H 45 D 34 T 6
+ box N*36 T H at 0 0 0
+ box 12 D T at 0 -D/2 8 times N 36 0 0
+ box 12 T 22 at 0 -D+T/2 8 times N 36 0 0
- cylinder 4.5 20 at 0 10 H-10 turn x 90 times 2 N*36-20 0 0
round 1

## toothbrush holder, porte brosse à dents, porte brosses à dents
N 4 D 34 H 80 T 4
+ box N*24+6 D H at 0 0 0
- cylinder 17 H at 0 0 T times N 24 0 0
- cylinder 6 T*5 at 0 0 -T times N 24 0 0
round 1.5

## battery holder, aa battery holder, battery tray, porte piles, support de piles
N 4 D 21 H 30 T 3
+ box N*17+4 D H at 0 0 0
- cylinder 14.9 H at 0 0 T times N 17 0 0

## sd card holder, card slot holder, memory card holder, porte carte sd, porte cartes sd
N 5 W 34 H 18 T 4
+ box W N*8+6 H at 0 0 0
- box 24.8 2.7 H at 0 0 T times N 0 8 0

## cable organizer, cable holder for desk, cable comb, range câbles, range-câbles
N 5 D 24 H 18 T 7
+ box N*(T+7)+4 D H at 0 0 0
- cylinder T D*3 at 0 D 9 turn x 90 times N T+7 0 0
- box T*0.7 D*3 H at 0 0 9 times N T+7 0 0

## comb, hair comb, peigne
N 26 D 60 H 3 T 14
+ box N*3.4+6 T H at 0 0 0
+ box 1.7 D-T+2 H at 0 -D/2+1 0 times N 3.4 0 0
+ box 4 D-T+2 H at 0 -D/2+1 0 times 2 N*3.4+2 0 0

## gear, gear wheel, cog, cogwheel, engrenage, roue dentée, pignon
N 20 W 44 H 8 T 5
+ gear W H teeth N at 0 0 0
- cylinder T H*3 at 0 0 -H

## table, small table, desk, table basse, bureau
W 100 D 60 H 50 T 5
+ box W D T at 0 0 H-T
+ box 7 7 H at 0 D/2-6 0 times 2 W-12 0 0
+ box 7 7 H at 0 -D/2+6 0 times 2 W-12 0 0

## chair, chaise
W 40 D 40 H 85 T 4
+ box W D T at 0 0 H*0.5
+ box W T H*0.5 at 0 D/2-T/2 H*0.5
+ box 5 5 H*0.5+1 at 0 D/2-2.5 0 times 2 W-5 0 0
+ box 5 5 H*0.5+1 at 0 -D/2+2.5 0 times 2 W-5 0 0

## chess pawn, pawn, pion, pion d'échecs, game piece
W 24 D 24 H 40
+ cylinder W H*0.1 at 0 0 0
+ cone W*0.8 H*0.55 top W*0.32 at 0 0 H*0.1
+ cylinder W*0.6 H*0.05 at 0 0 H*0.62
+ sphere H*0.35 at 0 0 H*0.65

## bird house, birdhouse, nest box, nichoir, cabane à oiseaux
W 120 D 120 H 170 T 5
+ box W D H-T at 0 0 0
+ box W+30 D+30 T at 0 0 H-T
+ cylinder 8 30 at 0 -D/2+2 H*0.38 turn x 90
- box W-2*T D-2*T H-3*T at 0 0 T
- cylinder 32 T*4 at 0 -D/2+T*2 H*0.62 turn x 90
- cylinder 6 T*4 at 0 0 -T times 3 25 0 0

## controller stand, controller holder, gamepad stand, support de manette, porte manette
W 90 D 95 H 110 T 7
+ box W D T at 0 0 0
+ box 34 T H-20 at 0 D/2-T/2-8 0
+ box W*0.8 D*0.6 T at 0 D*0.1 H-20-T
+ box W*0.8 T 20 at 0 -D*0.2+T/2 H-20-T
+ ramp 30 T 40 at 0 D/2-T-22 T turn z -90
round 2

## candle holder, tealight holder, tea light holder, bougeoir, porte bougie, photophore
W 60 D 60 H 24 T 16
+ cylinder W H at 0 0 0
- cylinder 40 T+1 at 0 0 H-T
round 1.5

## napkin holder, letter holder, porte serviettes, porte-serviettes, porte courrier
W 130 D 45 H 90 T 4
+ box W D T at 0 0 0
+ box W T H at 0 D/2-T/2 0
+ box W T H at 0 -D/2+T/2 0
round 1.5

## business card holder, card holder, porte cartes, porte-cartes, porte carte
W 100 D 45 H 32 T 4
+ box W D H at 0 0 0
- box W-2*T D*0.55 H at 0 2 T
- box 30 D H at 0 -D/2 T+6
round 1

## bowl, bol, saladier
W 130 D 130 H 60 T 3.5
+ cone W*0.55 H top W at 0 0 0
- cone W*0.55-2*T H top W-2*T at 0 0 T

## wheel, roue
W 60 D 60 H 16 T 6
+ cylinder W H at 0 0 0
- cylinder W-14 H at 0 0 H*0.7
- cylinder W-14 H at 0 0 -H*0.7
- cylinder T H*3 at 0 0 -H
- cylinder W*0.18 H*3 at 0 W*0.24 -H
- cylinder W*0.18 H*3 at 0 -W*0.24 -H
- cylinder W*0.18 H*3 at W*0.24 0 -H
- cylinder W*0.18 H*3 at -W*0.24 0 -H
