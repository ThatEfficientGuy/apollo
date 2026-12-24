# Small pictures Apollo can draw in Paint at once (server/painting.py)

One heading for each: its names, then what is wide for a height of 100 (or nothing: square). One line a part, from back to front. x goes to the right, y goes down, both 0 to 100.
box x y width height | oval x y width height | poly x y x y ... | line x y x y ... | curve x y x y ... | arc x y width height from to (with a colour to fill it: a dome)
then: a colour to fill it with ("*" is the colour the user asks for, else the one after it), "edge" and a colour or "none", "wide" and a number.

## house | maison | home | cottage | cabin | hut
box 70 8 9 26 brown
poly 4 46 50 6 96 46 dark red
box 14 46 72 50 *cream
box 42 64 17 32 brown
oval 54 79 3 3 yellow
box 21 56 14 14 light blue
box 66 56 14 14 light blue
line 28 56 28 70
line 21 63 35 63
line 73 56 73 70
line 66 63 80 63

## sun | soleil
line 50 2 50 18 edge *orange wide 4
line 50 82 50 98 edge *orange wide 4
line 2 50 18 50 edge *orange wide 4
line 82 50 98 50 edge *orange wide 4
line 16 16 27 27 edge *orange wide 4
line 73 73 84 84 edge *orange wide 4
line 16 84 27 73 edge *orange wide 4
line 73 27 84 16 edge *orange wide 4
oval 24 24 52 52 *yellow edge orange

## tree | arbre | oak
box 43 58 14 40 brown
oval 8 26 44 42 *green
oval 48 26 44 42 *green
oval 24 4 52 50 *green
oval 28 28 44 36 *green edge none

## fir tree | pine tree | pine | fir | christmas tree | sapin | sapin de noel
box 44 80 12 18 brown
poly 50 36 90 82 10 82 *dark green
poly 50 20 80 58 20 58 *dark green
poly 50 4 70 34 30 34 *dark green

## smiley | smiley face | smiling face | happy face | smile | face | visage | bonhomme sourire | visage souriant | emoji
oval 4 4 92 92 *yellow
oval 29 28 11 18 black
oval 60 28 11 18 black
arc 24 28 52 50 20 160 wide 4

## sad face | triste | sad smiley | visage triste | frowny face
oval 4 4 92 92 *yellow
oval 29 28 11 18 black
oval 60 28 11 18 black
arc 26 62 48 40 200 340 wide 4

## cat | chat | kitty | kitten
curve 74 88 94 82 95 60 88 48 edge *orange wide 7
oval 22 48 56 50 *orange
poly 22 34 24 3 46 17 *orange
poly 78 34 76 3 54 17 *orange
poly 27 25 28 11 38 18 pink edge none
poly 73 25 72 11 62 18 pink edge none
oval 18 12 64 48 *orange
oval 32 26 11 14 white
oval 57 26 11 14 white
oval 36 29 5 10 black edge none
oval 59 29 5 10 black edge none
poly 46 42 54 42 50 47 pink
curve 50 47 46 53 40 51
curve 50 47 54 53 60 51
line 38 45 12 41
line 38 49 12 51
line 62 45 88 41
line 62 49 88 51
oval 30 88 16 10 *orange
oval 54 88 16 10 *orange

## dog | chien | puppy | chiot
curve 76 80 94 70 92 52 edge *light brown wide 7
oval 24 50 54 48 *light brown
oval 20 8 60 50 *light brown
oval 8 10 20 42 dark brown
oval 72 10 20 42 dark brown
oval 34 32 32 24 cream
oval 33 22 8 11 black
oval 59 22 8 11 black
oval 44 33 12 8 black
line 50 41 50 47
arc 40 40 20 14 20 160
oval 46 50 8 8 pink
oval 30 88 16 10 *light brown
oval 54 88 16 10 *light brown

## car | voiture | auto = 180
poly 24 46 34 18 66 18 80 46 *red
poly 29 44 37 23 49 23 49 44 light blue
poly 52 44 52 23 64 23 74 44 light blue
poly 4 46 92 46 97 58 97 78 3 78 3 56 *red
oval 13 62 20 36 black
oval 18 71 10 18 light grey
oval 67 62 20 36 black
oval 72 71 10 18 light grey
box 91 54 6 9 yellow
box 3 55 4 8 orange
line 51 48 51 76

## flower | fleur | daisy | marguerite | tulip
line 50 50 50 98 edge green wide 4
oval 50 68 26 11 green
oval 24 78 26 11 green
oval 39 2 22 28 *pink
oval 39 38 22 28 *pink
oval 18 22 28 22 *pink
oval 54 22 28 22 *pink
oval 24 7 24 24 *pink
oval 52 7 24 24 *pink
oval 24 36 24 24 *pink
oval 52 36 24 24 *pink
oval 38 23 24 22 yellow

## cloud | nuage = 170
oval 4 40 34 50 *white
oval 62 40 34 50 *white
oval 20 12 38 62 *white
oval 46 20 34 58 *white
box 20 62 60 28 *white edge none
oval 22 30 56 52 *white edge none
line 21 90 79 90

## snowman | bonhomme de neige | snow man
line 30 48 6 32 edge brown wide 3
line 70 48 94 32 edge brown wide 3
oval 22 56 56 42 *white
oval 29 32 42 34 *white
oval 36 12 28 26 *white
box 30 13 40 4 black
box 38 0 24 14 black
oval 43 21 4 4 black
oval 53 21 4 4 black
poly 50 26 68 30 50 30 orange
box 36 35 28 5 red
oval 48 46 4 4 black
oval 48 54 4 4 black
oval 48 68 4 4 black

## boat | sailboat | ship | bateau | voilier
box 47 8 4 64 brown
poly 54 10 54 64 90 64 *white
poly 45 18 45 64 16 64 *white
poly 6 72 94 72 78 94 22 94 brown

## fish | poisson = 160
poly 74 50 97 20 92 50 97 80 *orange
poly 36 26 52 4 62 28 *orange
oval 4 18 76 64 *orange
arc 18 26 24 48 280 80
oval 14 34 9 14 white
oval 16 38 5 8 black
curve 5 58 11 62 17 60

## heart | coeur | cœur | love heart
heart 6 8 88 86 *red

## star | étoile | etoile
star 4 4 92 92 *yellow

## moon | lune | crescent | crescent moon | croissant de lune
moon 14 4 74 92 *yellow

## rocket | fusée | fusee | spaceship | space ship
poly 34 58 16 84 34 80 *red
poly 66 58 84 84 66 80 *red
poly 40 82 60 82 50 99 orange
poly 50 2 66 24 66 82 34 82 34 24 light grey
poly 50 2 66 24 34 24 *red
oval 41 34 18 18 light blue

## person | stickman | stick man | stick figure | man | bonhomme | personne | bonhomme bâton | boy | girl | guy | human = 60
oval 26 3 48 26 *white
line 50 29 50 64 wide 3
line 50 38 14 54 wide 3
line 50 38 86 54 wide 3
line 50 64 20 97 wide 3
line 50 64 80 97 wide 3
oval 38 12 6 4 black
oval 56 12 6 4 black
arc 37 11 26 13 25 155

## robot
line 50 14 50 4 wide 3
oval 45 0 10 8 red
box 26 13 48 30 *light grey
oval 35 21 11 11 light blue
oval 54 21 11 11 light blue
box 36 35 28 4 black
box 20 47 60 32 *light grey
box 6 49 11 26 *light grey
box 83 49 11 26 *light grey
box 28 81 16 17 *light grey
box 56 81 16 17 *light grey
box 34 54 32 13 yellow

## mountain | mountains | montagne | montagnes = 160
poly 40 100 70 22 100 100 *grey
poly 0 100 36 6 72 100 *grey
poly 36 6 47 34 40 29 35 38 29 30 25 34 white
poly 70 22 79 46 73 42 69 49 65 42 62 44 white

## rainbow | arc-en-ciel | arc en ciel = 200
arc 6 10 88 176 180 360 edge red wide 7
arc 12 22 76 152 180 360 edge orange wide 7
arc 18 34 64 128 180 360 edge yellow wide 7
arc 24 46 52 104 180 360 edge green wide 7
arc 30 58 40 80 180 360 edge blue wide 7
arc 36 70 28 56 180 360 edge purple wide 7

## butterfly | papillon
oval 6 8 42 44 *purple
oval 52 8 42 44 *purple
oval 14 48 34 40 *pink
oval 52 48 34 40 *pink
oval 18 20 18 18 yellow
oval 64 20 18 18 yellow
curve 49 20 44 8 36 3
curve 51 20 56 8 64 3
oval 46 18 8 68 black

## apple | pomme
curve 50 24 50 12 56 4 edge brown wide 4
oval 54 6 24 12 green
oval 10 22 48 72 *red
oval 42 22 48 72 *red
oval 26 26 48 66 *red edge none
oval 22 34 9 16 white edge none

## balloon | ballon | ballons | balloons = 60
curve 50 66 40 78 60 88 50 99
oval 6 2 88 60 *red
poly 42 66 58 66 50 60 *red
oval 24 12 14 14 white edge none

## cake | birthday cake | gâteau | gateau
box 48 12 5 24 light blue
oval 47 2 7 11 orange
box 22 36 56 24 *pink
box 8 60 84 32 *pink
curve 22 44 32 52 42 44 52 52 62 44 72 52 78 44 edge white wide 4
curve 8 70 20 80 32 70 44 80 56 70 68 80 80 70 92 78 edge white wide 4

## mouse | souris = 150
curve 82 70 98 60 92 40 edge pink wide 4
oval 18 26 66 60 *grey
oval 20 4 24 34 *grey
oval 25 10 14 22 pink
oval 40 6 22 32 *grey
oval 45 11 13 21 pink
oval 25 44 5 8 black
oval 13 58 10 12 pink
line 26 62 6 52
line 26 66 5 72

## bird | oiseau = 120
poly 74 48 98 34 94 62 *blue
oval 26 26 56 50 *blue
oval 10 14 38 38 *blue
poly 12 30 0 36 12 41 orange
oval 20 24 9 10 white
oval 22 27 5 6 black
poly 46 42 78 40 58 64 *light blue
line 48 76 48 92 edge orange wide 3
line 60 75 60 92 edge orange wide 3

## castle | château | chateau
box 6 30 22 66 *light grey
box 72 30 22 66 *light grey
box 26 48 48 48 *light grey
poly 3 30 17 6 31 30 red
poly 69 30 83 6 97 30 red
box 26 41 8 8 *light grey
box 41 41 8 8 *light grey
box 57 41 8 8 *light grey
box 41 68 18 28 brown
box 13 42 8 12 light blue
box 79 42 8 12 light blue

## ice cream | glace | icecream | ice cream cone = 60
poly 14 46 86 46 50 98 light brown
oval 8 22 84 34 *pink
oval 20 4 60 34 *white
oval 42 0 16 10 red

## pig | cochon
oval 12 20 76 72 *pink
poly 18 32 18 8 40 22 *pink
poly 82 32 82 8 60 22 *pink
oval 28 38 9 11 black
oval 63 38 9 11 black
oval 34 52 32 22 light pink
oval 41 59 6 9 dark red
oval 53 59 6 9 dark red
arc 36 66 28 16 25 155

## ghost | fantôme | fantome
poly 12 96 12 44 16 26 28 12 50 5 72 12 84 26 88 44 88 96 75 84 62 96 50 84 38 96 25 84 *white
oval 30 32 13 18 black
oval 57 32 13 18 black
oval 42 58 16 16 black

## umbrella | parapluie
line 50 10 50 86 edge brown wide 4
arc 34 76 17 20 0 180 edge brown wide 4
arch 4 8 92 88 *red

## dragon = 130
curve 66 66 82 80 92 72 88 58 96 50 edge *dark green wide 8
poly 90 52 100 40 99 56 *dark green
poly 44 42 30 8 52 20 62 4 70 22 88 16 66 50 *orange
line 44 42 52 20 wide 1.2
line 56 46 70 22 wide 1.2
oval 30 38 44 42 *green
oval 38 48 24 30 cream
oval 38 72 10 18 *green
oval 58 72 10 18 *green
curve 38 52 30 44 28 36 26 30 edge *green wide 12
poly 22 14 26 2 31 13 yellow
poly 30 14 38 4 38 17 yellow
oval 12 12 30 22 *green
oval 4 20 20 13 *green
oval 27 15 7 8 white
oval 28 17 4 5 black
oval 7 23 2.5 3 black
poly 4 30 0 24 0 40 2 34 orange edge red

## dinosaur | dino | dinosaure | t-rex | trex | t rex = 130
poly 60 48 84 62 100 60 88 76 58 76 *green
oval 32 34 40 46 *green
oval 40 44 22 32 cream edge none
box 40 74 10 20 *green
box 56 74 10 20 *green
oval 36 90 16 8 *green
oval 52 90 16 8 *green
poly 34 26 50 26 52 50 34 52 *green edge none
round 10 6 40 26 *green
line 12 24 34 24
poly 15 24 18 29 21 24 white
poly 23 24 26 29 29 24 white
oval 33 10 7 8 white
oval 34 12 4 5 black
oval 13 11 2.5 3 black
line 35 54 26 56 26 62 wide 3
line 42 58 33 61 33 67 wide 3

## penguin | pingouin | manchot = 75
oval 14 22 72 72 black
oval 26 38 48 54 white
oval 22 2 56 46 black
oval 27 12 26 28 white edge none
oval 47 12 26 28 white edge none
oval 35 18 9 11 black
oval 56 18 9 11 black
poly 41 30 59 30 50 40 orange
poly 16 44 2 70 20 66 black
poly 84 44 98 70 80 66 black
oval 22 88 24 10 orange
oval 54 88 24 10 orange

## elephant | éléphant = 130
box 34 66 10 28 *grey
box 72 66 10 28 *grey
oval 28 26 62 52 *grey
curve 88 44 95 50 94 60 wide 2.5
box 45 70 10 26 *grey
box 63 70 10 26 *grey
curve 14 40 9 56 9 70 17 76 edge *grey wide 11
oval 8 16 38 40 *grey
oval 32 12 28 46 *light grey
oval 16 28 6 8 white
oval 18 30 3.5 5 black
poly 20 52 26 64 28 52 white

## guitar | guitare = 60
box 44 6 12 52 brown
round 40 0 20 12 dark grey
oval 22 42 56 28 *orange
oval 12 60 76 40 *orange
oval 23 48 54 34 *orange edge none
oval 36 56 28 16 black
box 34 82 32 5 dark grey
line 46 4 46 84 edge white wide 1
line 50 4 50 84 edge white wide 1
line 54 4 54 84 edge white wide 1

## cup of coffee | coffee | coffee cup | cup | mug | cup of tea | tea | tasse | café | tasse de café
arc 66 44 28 30 270 90 wide 6
poly 14 38 78 38 72 84 20 84 *white
oval 14 30 64 16 *white
oval 19 33 54 10 brown
curve 34 24 30 17 38 11 34 4 edge grey wide 2.5
curve 50 24 46 17 54 11 50 4 edge grey wide 2.5
curve 64 24 60 17 68 11 64 4 edge grey wide 2.5
oval 6 84 80 10 *light grey

## astronaut | spaceman | cosmonaute | astronaute = 80
round 20 44 60 34 light grey
round 26 44 48 40 *white
oval 8 48 22 14 *white
oval 70 48 22 14 *white
round 29 78 18 20 *white
round 53 78 18 20 *white
oval 20 2 60 50 *white
oval 28 10 44 34 dark blue
oval 34 14 16 9 light blue edge none
round 38 58 24 14 light grey
oval 42 62 5 5 red
oval 53 62 5 5 green

## bicycle | bike | vélo | velo | bicyclette = 160
oval 3 42 36 54 edge black wide 4
oval 61 42 36 54 edge black wide 4
line 21 69 38 36 66 36 48 69 21 69 edge *red wide 4
line 48 69 36 30 edge *red wide 4
line 79 69 65 28 edge *red wide 4
line 30 28 42 28 wide 5
line 65 28 65 20 74 20 wide 4
oval 44 62 8 13 dark grey

## pirate ship | bateau pirate | pirate boat = 110
line 50 4 50 72 edge brown wide 4
line 26 22 26 72 edge brown wide 4
line 75 24 75 72 edge brown wide 4
poly 33 16 67 16 72 48 28 48 *cream
poly 14 28 38 28 41 54 10 54 *cream
poly 64 30 86 30 90 54 61 54 *cream
poly 50 2 68 6 50 12 black
oval 44 22 12 13 black
oval 46 26 3 4 white edge none
oval 51 26 3 4 white edge none
poly 2 58 98 58 84 86 16 86 brown
line 6 66 94 66 wide 1.2
oval 24 69 9 10 black
oval 44 69 9 10 black
oval 64 69 9 10 black
curve 0 88 12 82 25 88 38 82 50 88 62 82 75 88 88 82 100 88 edge blue wide 4

## rabbit | bunny | lapin = 70
oval 24 0 17 42 *light grey
oval 59 0 17 42 *light grey
oval 28 5 9 32 pink edge none
oval 63 5 9 32 pink edge none
oval 74 68 18 14 white
oval 20 52 60 46 *light grey
oval 32 60 36 36 white
oval 20 28 60 40 *light grey
oval 33 40 9 11 black
oval 58 40 9 11 black
oval 45 51 10 6 pink
line 50 57 50 61
arc 40 56 10 7 0 180
arc 50 56 10 7 0 180
oval 18 90 26 9 *light grey
oval 56 90 26 9 *light grey

## bear | teddy bear | teddy | ours | ourson | nounours = 80
oval 16 4 24 22 *brown
oval 60 4 24 22 *brown
oval 6 48 24 30 *brown
oval 70 48 24 30 *brown
oval 18 44 64 50 *brown
oval 30 52 40 36 cream
oval 18 78 24 20 *brown
oval 58 78 24 20 *brown
oval 18 8 64 46 *brown
oval 34 28 32 22 cream
oval 32 20 7 8 black
oval 61 20 7 8 black
oval 44 30 12 8 black
arc 42 34 16 12 20 160 wide 2

## duck | canard | rubber duck = 110
poly 72 52 98 38 88 68 *yellow
oval 18 42 70 48 *yellow
oval 14 8 42 44 *yellow
poly 17 26 0 30 3 38 19 38 orange
oval 28 20 9 11 white
oval 29 23 5 7 black
oval 44 56 32 22 *yellow
curve 0 92 14 86 28 92 42 86 56 92 70 86 84 92 100 86 edge blue wide 4

## frog | grenouille = 115
oval 4 58 30 32 *green
oval 66 58 30 32 *green
oval 16 34 68 56 *green
oval 18 14 24 26 *green
oval 58 14 24 26 *green
oval 23 18 14 16 white
oval 63 18 14 16 white
oval 28 22 6 9 black
oval 66 22 6 9 black
oval 30 60 40 28 cream edge none
arc 26 36 48 24 15 165 wide 3
oval 14 84 28 10 *green
oval 58 84 28 10 *green

## turtle | tortoise | tortue = 150
oval 74 34 24 30 *green
poly 8 66 0 72 12 74 *green
oval 18 66 16 24 *green
oval 58 66 16 24 *green
round 8 60 74 16 cream
arc 10 14 70 104 180 360 dark green
line 10 66 80 66
line 34 22 30 65 wide 1.5
line 56 22 60 65 wide 1.5
line 17 44 73 44 wide 1.5
oval 87 42 4 6 black
arc 84 46 12 12 20 120 wide 2

## snake | serpent = 130
curve 6 88 22 74 38 88 54 76 70 86 78 64 58 54 44 40 56 22 72 24 wide 17
curve 6 88 22 74 38 88 54 76 70 86 78 64 58 54 44 40 56 22 72 24 edge *green wide 13
oval 64 10 26 26 *green
oval 78 14 6 8 white
oval 80 16 3 5 black
line 89 25 97 25 100 21 edge red wide 2
line 97 25 100 29 edge red wide 2

## spider | araignée = 130
curve 36 50 20 28 4 44 wide 3
curve 36 56 16 46 2 66 wide 3
curve 38 62 18 64 8 88 wide 3
curve 64 50 80 28 96 44 wide 3
curve 64 56 84 46 98 66 wide 3
curve 62 62 82 64 92 88 wide 3
line 50 0 50 26 wide 1.5
oval 32 42 36 44 *black
oval 37 24 26 28 *black
oval 41 31 8 10 white
oval 51 31 8 10 white
oval 44 34 3 5 black
oval 53 34 3 5 black

## bee | abeille | bumblebee = 130
oval 36 4 22 42 light blue
oval 54 4 22 42 light blue
poly 88 54 100 58 88 63 black
oval 22 32 68 52 *yellow
poly 42 34 52 32 52 84 42 82 black
poly 62 33 72 36 72 80 62 83 black
oval 6 34 30 40 *yellow
line 16 36 8 18 wide 2
line 24 35 22 16 wide 2
oval 5 14 5 7 black
oval 20 12 5 7 black
oval 12 46 6 9 black
arc 9 50 14 16 20 140 wide 2

## airplane | plane | aeroplane | avion | jet = 190
poly 78 44 90 14 99 14 95 46 *blue
round 6 38 88 26 *white
poly 38 52 66 52 60 92 50 92 *blue
poly 42 40 60 40 58 16 51 16 *blue
oval 26 44 4 8 light blue
oval 34 44 4 8 light blue
oval 66 44 4 8 light blue
oval 74 44 4 8 light blue
poly 9 42 18 40 18 49 7 49 light blue

## train | locomotive = 160
box 58 18 34 52 *red
box 54 12 42 7 dark grey
box 66 26 18 18 light blue
round 12 38 50 32 *green
box 20 18 10 22 dark grey
box 17 14 16 6 dark grey
arc 38 28 14 20 180 360 yellow
box 6 66 88 10 dark grey
oval 12 68 17 27 black
oval 34 68 17 27 black
oval 62 62 24 34 black
oval 17 76 7 11 light grey
oval 39 76 7 11 light grey
oval 69 72 10 14 light grey
poly 6 68 0 80 10 80 dark grey
oval 20 2 12 11 light grey edge none
oval 30 -4 16 13 light grey edge none

## truck | lorry | camion = 180
box 4 18 58 54 *blue
poly 62 34 82 34 95 52 95 72 62 72 *red
poly 67 39 80 39 88 52 67 52 light blue
box 2 70 94 6 dark grey
oval 12 64 18 32 black
oval 38 64 18 32 black
oval 72 64 18 32 black
oval 17 73 8 14 light grey
oval 43 73 8 14 light grey
oval 77 73 8 14 light grey

## bus | school bus | autobus = 190
round 3 14 94 64 *yellow
box 9 24 13 22 light blue
box 25 24 13 22 light blue
box 41 24 13 22 light blue
box 57 24 13 22 light blue
box 76 24 14 46 light blue
line 83 24 83 70
line 4 54 74 54 wide 3
oval 14 64 16 32 black
oval 58 64 16 32 black
oval 18 72 8 16 light grey
oval 62 72 8 16 light grey

## sword | épée | epee = 45
poly 40 14 50 0 60 14 60 66 40 66 *light grey
line 50 6 50 66 wide 1.5
round 14 65 72 8 yellow
box 42 73 16 18 brown
oval 38 90 24 10 yellow

## key | clé | clef = 220
box 38 44 58 12 *yellow
box 78 54 6 18 *yellow
box 88 54 6 24 *yellow
oval 2 12 40 76 *yellow
oval 11 30 17 40 white

## crown | couronne = 130
poly 8 84 4 24 28 54 50 12 72 54 96 24 92 84 *yellow
box 8 78 84 14 *yellow
oval 0 16 9 12 red
oval 45.5 4 9 12 red
oval 91 16 9 12 red
oval 24 80 7 9 blue
oval 46 80 7 9 red
oval 69 80 7 9 blue

## pizza | pizza slice | slice of pizza | part de pizza = 90
poly 50 98 6 20 94 20 yellow
round 2 8 96 17 brown
oval 26 32 18 17 *red
oval 56 30 19 18 *red
oval 42 58 17 16 *red
oval 48 42 5 5 green
oval 34 52 5 5 green
oval 62 54 5 5 green

## banana | banane = 120
curve 12 24 22 58 50 76 84 70 94 58 72 58 46 48 30 18 12 24 wide 4
poly 12 24 16 44 26 60 40 71 56 76 74 74 88 66 94 58 82 59 66 57 50 50 38 38 30 18 *yellow
poly 12 24 30 18 26 6 17 8 brown
poly 94 58 88 66 96 66 brown

## book | open book | livre = 140
poly 2 20 50 28 98 20 98 82 50 92 2 82 *red
poly 6 14 28 12 50 22 50 86 28 76 6 78 white
poly 94 14 72 12 50 22 50 86 72 76 94 78 white
line 14 28 42 33 wide 1.3
line 14 40 42 45 wide 1.3
line 14 52 42 57 wide 1.3
line 14 64 42 69 wide 1.3
line 58 33 86 28 wide 1.3
line 58 45 86 40 wide 1.3
line 58 57 86 52 wide 1.3
line 58 69 86 64 wide 1.3

## clock | horloge | watch | montre
oval 3 3 94 94 *white wide 5
line 50 8 50 16 wide 4
line 50 84 50 92 wide 4
line 8 50 16 50 wide 4
line 84 50 92 50 wide 4
line 50 50 50 22 wide 4
line 50 50 72 60 wide 5
oval 46 46 8 8 black

## cactus = 85
round 12 32 14 30 *green
round 12 52 36 13 *green
round 74 22 14 34 *green
round 52 46 36 13 *green
round 37 4 26 78 *green
line 45 12 45 74 edge dark green wide 1.5
line 55 12 55 74 edge dark green wide 1.5
box 24 76 52 8 orange
poly 28 84 72 84 66 99 34 99 orange

## mushroom | champignon | toadstool
round 34 46 32 50 cream
arc 4 6 92 92 180 360 *red
line 4 52 96 52
oval 20 26 15 14 white
oval 44 12 17 15 white
oval 68 28 14 13 white
oval 46 36 11 10 white

## pumpkin | jack o'lantern | jack o lantern | halloween pumpkin | citrouille = 115
round 45 2 10 20 green
oval 4 18 38 74 *orange
oval 58 18 38 74 *orange
oval 20 15 34 80 *orange
oval 46 15 34 80 *orange
poly 26 48 36 32 44 48 black
poly 56 48 64 32 74 48 black
poly 45 60 50 50 55 60 black
poly 22 64 32 70 40 65 50 71 60 65 68 70 78 64 66 84 50 88 34 84 black

## gift | present | gift box | cadeau
round 10 38 80 58 *red
round 4 26 92 18 *red
box 43 26 14 70 yellow
oval 18 4 32 22 yellow
oval 50 4 32 22 yellow
oval 27 9 15 11 white
oval 58 9 15 11 white
oval 43 14 14 14 yellow

## light bulb | lightbulb | bulb | ampoule = 70
oval 10 2 80 64 *yellow
poly 32 58 68 58 64 74 36 74 *yellow edge none
curve 40 58 38 40 46 46 50 36 54 46 62 40 60 58 edge orange wide 2.5
round 34 72 32 8 grey
round 34 80 32 8 grey
round 40 88 20 9 dark grey

## whale | baleine = 150
curve 34 26 30 12 20 10 edge blue wide 3
curve 34 26 38 12 48 10 edge blue wide 3
poly 84 62 82 32 92 42 100 30 98 60 88 74 *blue
arc 4 26 84 120 180 360 *blue
poly 4 86 88 86 80 95 14 95 cream
oval 16 62 5 8 white
oval 17 64 3 5 black
arc 2 66 22 16 20 120 wide 2
poly 42 84 58 84 52 98 dark blue

## shark | requin = 200
poly 40 34 56 6 60 36 *grey
poly 84 50 100 16 96 50 100 82 *grey
oval 4 28 86 44 *grey
poly 12 62 80 62 60 71 34 71 white edge none
poly 42 64 58 64 62 92 *grey
oval 17 40 4 9 white
oval 18 43 2.5 5 black
poly 7 56 11 64 13 57 16 65 19 58 22 66 25 58 white
line 58 42 57 58 wide 1.5
line 62 42 61 58 wide 1.5

## skull | crâne | crane | tête de mort = 85
oval 6 2 88 70 *white
round 26 58 48 38 *white
box 27 56 46 14 *white edge none
oval 20 30 24 24 black
oval 56 30 24 24 black
poly 50 50 44 62 56 62 black
line 38 74 38 95 wide 2
line 50 74 50 95 wide 2
line 62 74 62 95 wide 2

## football | soccer ball | soccer | ballon de foot | ballon de football
oval 3 3 94 94 *white
poly 50 32 67 45 61 65 39 65 33 45 black
line 50 32 50 12 wide 2.5
line 67 45 86 38 wide 2.5
line 61 65 73 82 wide 2.5
line 39 65 27 82 wide 2.5
line 33 45 14 38 wide 2.5
poly 50 4 36 7 50 14 64 7 black
poly 96 44 90 28 84 38 90 52 black
poly 4 44 10 28 16 38 10 52 black
poly 76 88 86 78 72 80 66 92 black
poly 24 88 14 78 28 80 34 92 black

## speech bubble | bubble | bulle | bulle de bd = 150
round 3 4 94 66 *white
poly 20 68 38 68 16 97 *white edge none
line 20 70 16 97 38 70

## sheep | lamb | mouton | agneau = 125
box 24 66 7 30 dark grey
box 54 66 7 30 dark grey
oval 4 40 24 26 *white
oval 10 20 26 28 *white
oval 28 12 26 28 *white
oval 46 20 26 28 *white
oval 52 42 24 26 *white
oval 34 52 26 24 *white
oval 14 52 26 24 *white
oval 14 26 52 42 *white edge none
oval 66 22 28 38 dark grey
oval 58 26 14 9 dark grey
oval 78 32 7 8 white edge none
oval 81 34 3.5 4.5 black edge none
