# Things Apollo can build in Blender at once (server/shapes.py)

One heading for each: its names, its true height in meters, then one part a line in the language of blender.py. The first part has the main colour. A place is made of other things (lines that begin with "thing").

## snowman | snow man | bonhomme de neige | bonhomme = 1.8
sphere Body; 1.2; on floor; white
sphere Middle; 0.88; at 0 0 1.36; white
sphere Head; 0.62; at 0 0 1.98; white
cone Nose; 0.1 0.1 0.36; front of Head; orange
sphere Eye; 0.07; front of Head, right 0.1, up 0.1; black; both sides
sphere Button; 0.08; front of Middle, up 0.2; black
sphere Button; 0.08; front of Middle; black
sphere Button; 0.08; front of Middle, down 0.2; black
cylinder Arm; 0.05 0.05 0.75; right of Middle, up 0.12; brown; both sides; tilt 30
torus Scarf; 0.66 0.66 0.16; at 0 0 1.72; red
cylinder Brim; 0.62 0.62 0.04; at 0 0 2.24; black
cylinder Hat; 0.4 0.4 0.36; on Brim; black

## tree | arbre | oak = 4
cylinder Trunk; 0.4 0.4 1.8; on floor; brown
sphere Leaves; 2.2 2.2 1.9; at 0 0 2.5; green
sphere Leaves; 1.4 1.4 1.2; at 0.7 0.2 2.1; green
sphere Leaves; 1.3 1.3 1.1; at -0.65 -0.25 2.2; green
sphere Leaves; 1.3 1.3 1.1; at 0.1 -0.3 3.2; light green

## pine tree | pine | fir | fir tree | sapin = 4.5
cylinder Trunk; 0.3 0.3 0.7; on floor; brown
cone Leaves; 2 2 1.3; at 0 0 1.2; dark green
cone Leaves; 1.6 1.6 1.2; at 0 0 1.95; dark green
cone Leaves; 1.15 1.15 1.1; at 0 0 2.65; dark green

## christmas tree | xmas tree | sapin de noel | sapin de noël | arbre de noël = 2.2
cylinder Trunk; 0.3 0.3 0.5; on floor; brown
cone Leaves; 2 2 1.3; at 0 0 1.05; dark green
cone Leaves; 1.6 1.6 1.2; at 0 0 1.8; dark green
cone Leaves; 1.15 1.15 1.1; at 0 0 2.5; dark green
star Star; 0.45 0.45 0.1; at 0 0 3.2; gold; turn 90 0 0; glow
sphere Ball; 0.16; at 0 0 0.5; red; shiny; circle 9 radius 0.92
sphere Ball; 0.15; at 0 0 1.32; gold; circle 7 radius 0.72
sphere Ball; 0.14; at 0 0 2.05; blue; shiny; circle 6 radius 0.5
cube Gift; 0.4 0.4 0.35; at 0.95 -0.7 0.175; red
cube Ribbon; 0.41 0.08 0.36; at 0.95 -0.7 0.18; gold
cube Present; 0.5 0.35 0.25; at -0.9 -0.8 0.125; light blue
cube Bow; 0.08 0.36 0.26; at -0.9 -0.8 0.13; white

## palm tree | palm | palmier = 5
cylinder Trunk; 0.28 0.28 1.5; on floor; brown
cylinder Trunk; 0.24 0.24 1.5; at 0.08 0 2.1; brown; turn 0 7 0
sphere Leaf; 1.7 0.42 0.1; at 0 0 2.75; green; turn 0 24 0; circle 7 radius 0.75
sphere Coconut; 0.22; at 0 0 2.62; dark brown; circle 3 radius 0.2

## bush | hedge | buisson = 0.9
sphere Leaves; 1.2 1.2 0.9; at 0 0 0.4; green
sphere Leaves; 0.9 0.9 0.7; at 0.5 0.1 0.32; green
sphere Leaves; 0.9 0.9 0.7; at -0.5 -0.1 0.32; dark green

## flower | fleur | daisy | marguerite = 0.5
cylinder Stem; 0.05 0.05 1; on floor; green
sphere Petal; 0.34 0.2 0.06; at 0 0 1.02; white; circle 8 radius 0.24
sphere Middle; 0.26 0.26 0.14; at 0 0 1.05; yellow
sphere Leaf; 0.4 0.16 0.05; at 0.2 0 0.4; green; turn 0 -30 0
sphere Leaf; 0.4 0.16 0.05; at -0.2 0 0.55; green; turn 0 30 0

## rose | red rose = 0.6
cylinder Stem; 0.05 0.05 1.1; on floor; dark green
sphere Bud; 0.26 0.26 0.32; at 0 0 1.22; dark red
sphere Petal; 0.1 0.28 0.28; at 0 0 1.18; red; turn 0 15 0; circle 5 radius 0.13
sphere Leaf; 0.4 0.16 0.05; at 0.2 0 0.5; green; turn 0 -30 0
sphere Leaf; 0.4 0.16 0.05; at -0.2 0 0.7; green; turn 0 30 0

## mushroom | champignon = 0.2
cylinder Stem; 0.4 0.4 0.8; on floor; beige; bevel 0.06
dome Cap; 1.3 1.3 0.6; at 0 0 1; red; shiny
sphere Spot; 0.2 0.2 0.08; at 0 0 1.12; white; turn 0 60 0; circle 6 radius 0.52
sphere Spot; 0.22 0.22 0.08; at 0 0 1.29; white

## cactus = 1.8
cylinder Body; 0.5 0.5 1.8; on floor; green; bevel 0.2
cylinder Branch; 0.24 0.24 0.5; right of Body, up 0.05; green
cylinder Arm; 0.24 0.24 0.7; at 0.7 0 1.2; green; bevel 0.1
cylinder Branch; 0.24 0.24 0.45; left of Body, up 0.25; green
cylinder Arm; 0.24 0.24 0.6; at -0.65 0 1.4; green; bevel 0.1
sphere Flower; 0.2; at 0 0 1.85; pink

## rock | stone | boulder | rocher | caillou = 0.9
icosphere Rock; 1.4 1.1 0.9; at 0 0 0.38; grey; rough 0.12
icosphere Pebble; 0.5 0.4 0.32; at 0.8 -0.35 0.13; dark grey; rough 0.05

## mountain | montagne = 60
cone Mountain; 6 6 3.6; on floor; grey; rough 0.35
cone Peak; 1.95 1.95 1.2; at 0 0 3.02; white; rough 0.1
cone Hill; 4 4 2; at 2.6 0.8 1; dark grey; rough 0.25
cone Hill; 3.6 3.6 1.7; at -2.5 0.6 0.85; dark grey; rough 0.25

## cloud | nuage = 3
sphere Cloud; 1.4 1.1 1; at 0 0 2.5; white
sphere Cloud; 1 0.9 0.75; at 0.8 0 2.35; white
sphere Cloud; 1 0.9 0.75; at -0.8 0 2.35; white
sphere Cloud; 0.7 0.7 0.5; at 1.4 0 2.25; white
sphere Cloud; 0.7 0.7 0.5; at -1.4 0 2.25; white

## island | ile | île = 4
dome Sand; 7 7 0.9; on floor; beige
cylinder Water; 14 14 0.12; at 0 0 0.06; turquoise; shiny
cylinder Trunk; 0.24 0.24 2.4; at 0.6 0.2 1.9; brown; turn 0 8 0
sphere Leaf; 1.5 0.4 0.1; at 0.78 0.2 3.05; green; turn 0 20 0
sphere Leaf; 1.5 0.4 0.1; at 0.78 0.2 3.05; green; turn 0 20 60
sphere Leaf; 1.5 0.4 0.1; at 0.78 0.2 3.05; green; turn 0 20 120
icosphere Rock; 0.7 0.5 0.45; at -1.3 -0.8 0.75; grey

## house | home | maison | cottage = 5.5
cube Walls; 5 4 2.6; on floor; beige
roof Roof; 5.8 5 1.7; on Walls; dark red
cube Door; 0.95 0.1 1.8; at 0 -2.03 0.9; brown
sphere Handle; 0.1; at 0.32 -2.1 0.9; gold
cube Window; 0.95 0.08 0.95; at 1.6 -2.02 1.45; light blue; shiny; both sides
cube Frame; 1.1 0.05 1.1; at 1.6 -2.01 1.45; white; both sides
cube Side window; 0.08 1.1 0.95; right of Walls, up 0.15; light blue; shiny; both sides
cube Chimney; 0.5 0.5 1.4; at 1.4 0.9 3.8; dark red
cube Step; 1.4 0.6 0.14; at 0 -2.3 0.07; grey

## castle | chateau | château | fortress = 14
cube Wall; 6 5 2.4; on floor; grey
cube Battlement; 0.45 0.3 0.4; at -2.1 -2.35 2.6; grey; times 6 step 0.84 0 0
cube Battlement; 0.45 0.3 0.4; at -2.1 2.35 2.6; grey; times 6 step 0.84 0 0
cylinder Tower; 1.5 1.5 4; at 3 2.5 2; light grey; four corners
cone Tower roof; 1.9 1.9 1.4; at 3 2.5 4.7; dark blue; four corners
cylinder Flag pole; 0.05 0.05 0.8; at 3 2.5 5.6; dark brown; four corners
cube Flag; 0.45 0.03 0.28; at 3.24 2.5 5.82; red
cube Flag; 0.45 0.03 0.28; at -2.76 2.5 5.82; red
cube Flag; 0.45 0.03 0.28; at 3.24 -2.5 5.82; red
cube Flag; 0.45 0.03 0.28; at -2.76 -2.5 5.82; red
cube Keep; 2.4 2.2 4; at 0 0.6 2; light grey
pyramid Keep roof; 2.8 2.6 1.4; on Keep; dark blue
cube Gate; 1.3 0.2 1.6; at 0 -2.5 0.8; dark brown
cube Window; 0.3 0.1 0.6; at 0.5 -0.53 3.1; black; both sides

## tower | tour = 12
cylinder Tower; 2 2 5; on floor; light grey
cylinder Top; 2.5 2.5 0.5; on Tower; grey
cube Battlement; 0.3 0.45 0.4; at 0 0 5.68; grey; circle 8 radius 1.08
cube Door; 0.7 0.15 1.3; at 0 -0.98 0.65; dark brown
cube Window; 0.25 0.15 0.6; at 0 -0.98 3.2; black

## lighthouse | phare = 18
cylinder Base; 2.6 2.6 0.4; on floor; grey
cylinder Tower; 1.7 1.7 1.3; on Base; white
cylinder Stripe; 1.6 1.6 1.2; on Tower; red
cylinder Tower 2; 1.5 1.5 1.2; on Stripe; white
cylinder Balcony; 2 2 0.14; on Tower 2; dark grey
cylinder Lamp; 1 1 0.8; on Balcony; yellow; glow
cone Roof; 1.4 1.4 0.7; on Lamp; red
cube Door; 0.55 0.1 1; at 0 -0.86 0.9; dark brown

## windmill | moulin = 9
cone Tower; 3 3 5; on floor; beige; tip 0.6
cone Roof; 2.1 2.1 1.2; on Tower; brown
cylinder Axle; 0.18 0.18 1; at 0 -1 4.6; dark brown; turn 90 0 0
cube Blade; 0.5 0.06 2.2; at 0 -1.5 5.8; white
cube Blade; 0.5 0.06 2.2; at 0 -1.5 3.4; white
cube Blade; 2.2 0.06 0.5; at 1.2 -1.5 4.6; white; both sides
cube Door; 0.7 0.3 1.3; at 0 -1.32 0.65; dark brown

## tent | tente = 1.5
roof Tent; 2.6 2 1.4; on floor; orange; turn 0 0 90
pyramid Opening; 0.7 0.1 0.95; at 0 -1.3 0.475; dark brown
cylinder Pole; 0.05 0.05 1.6; at 0 -1.3 0.8; brown

## church | eglise | église = 14
cube Hall; 3 5 2.6; on floor; white
roof Roof; 5.4 3.6 1.5; on Hall; dark grey; turn 0 0 90
cube Tower; 1.4 1.4 4.2; at 0 -2.9 2.1; white
pyramid Spire; 1.6 1.6 2.2; on Tower; dark grey
cube Cross; 0.07 0.07 0.7; at 0 -2.9 6.7; gold
cube Cross arm; 0.42 0.07 0.07; at 0 -2.9 6.8; gold
cube Door; 0.8 0.1 1.5; at 0 -3.62 0.75; brown
cube Window; 0.08 0.45 1.2; at 1.5 -0.6 1.5; light blue; both sides
cube Window; 0.08 0.45 1.2; at 1.5 1 1.5; light blue; both sides

## skyscraper | building | office building | gratte ciel | gratte-ciel | immeuble = 40
cube Building; 3 3 9; on floor; dark grey
cube Windows; 3.06 2.6 0.4; at 0 0 1.4; light blue; shiny; times 9 step 0 0 0.85
cube Windows; 2.6 3.06 0.4; at 0 0 1.4; light blue; shiny; times 9 step 0 0 0.85
cube Top; 1.6 1.6 0.7; on Building; grey
cylinder Antenna; 0.08 0.08 1.6; on Top; red
cube Door; 1 0.12 1; at 0 -1.5 0.5; black

## well | puits = 2.4
tube Wall; 1.6 1.6 0.8; on floor; grey
cylinder Water; 1.3 1.3 0.1; at 0 0 0.4; blue; shiny
cylinder Post; 0.1 0.1 1.8; at 0.72 0 0.9; brown; both sides
roof Roof; 2 1.4 0.6; at 0 0 2.05; dark red
cylinder Bar; 0.08 0.08 1.5; at 0 0 1.5; brown; turn 0 90 0
cylinder Rope; 0.03 0.03 0.6; at 0 0 1.2; beige
cone Bucket; 0.32 0.32 0.3; at 0 0 0.8; dark brown; turn 180 0 0; tip 0.75

## bridge | pont = 2
cube Deck; 6 1.8 0.18; at 0 0 1.2; brown
cube Rail; 6 0.08 0.1; at 0 0.85 1.95; dark brown; four corners
cube Post; 0.1 0.1 0.75; at -2.8 0.85 1.62; dark brown; times 5 step 1.4 0 0
cube Post; 0.1 0.1 0.75; at -2.8 -0.85 1.62; dark brown; times 5 step 1.4 0 0
cube Pillar; 0.5 1.6 1.15; at 1.6 0 0.57; grey; both sides

## fence | barriere | barrière | cloture | clôture = 1.1
cube Board; 0.16 0.05 1; at -1.5 0 0.5; white; times 11 step 0.3 0 0
cube Rail; 3.4 0.05 0.12; at 0 0.05 0.3; white
cube Rail; 3.4 0.05 0.12; at 0 0.05 0.75; white

## stairs | staircase | steps | escalier | escaliers = 1.4
cube Step; 1.4 0.3 0.2; at 0 0 0.1; grey
cube Step; 1.4 0.3 0.4; at 0 0.3 0.2; grey
cube Step; 1.4 0.3 0.6; at 0 0.6 0.3; grey
cube Step; 1.4 0.3 0.8; at 0 0.9 0.4; grey
cube Step; 1.4 0.3 1; at 0 1.2 0.5; grey
cube Step; 1.4 0.3 1.2; at 0 1.5 0.6; grey
cube Step; 1.4 0.3 1.4; at 0 1.8 0.7; grey

## door | porte = 2.1
cube Door; 0.9 0.06 2; at 0 0 1; brown
cube Panel; 0.6 0.08 0.7; at 0 0 1.45; dark brown
cube Panel; 0.6 0.08 0.7; at 0 0 0.55; dark brown
cube Frame; 0.1 0.14 2.1; at 0.5 0 1.05; white; both sides
cube Frame top; 1.1 0.14 0.1; at 0 0 2.05; white
sphere Handle; 0.08; at 0.36 -0.07 1; gold

## bench | banc = 0.95
cube Seat; 1.6 0.42 0.06; at 0 0 0.45; brown
cube Back; 1.6 0.05 0.14; at 0 0.22 0.68; brown
cube Back; 1.6 0.05 0.14; at 0 0.24 0.88; brown
cube Leg; 0.07 0.42 0.45; at 0.65 0 0.22; dark grey; both sides
cube Support; 0.07 0.05 0.55; at 0.65 0.26 0.7; dark grey; both sides

## street lamp | street light | lamppost | lamp post | lampadaire | reverbere | réverbère = 3.6
cylinder Base; 0.35 0.35 0.2; on floor; black
cylinder Pole; 0.1 0.1 3; on Base; black
cube Lamp; 0.34 0.34 0.42; at 0 0 3.4; yellow; glow
pyramid Roof; 0.52 0.52 0.22; at 0 0 3.72; black

## traffic light | traffic lights | feu rouge | feu tricolore = 3.6
cylinder Pole; 0.12 0.12 2.4; on floor; dark grey
cube Box; 0.42 0.3 1.15; on Pole; black; bevel 0.04
sphere Red light; 0.26 0.12 0.26; front of Box, up 0.34; red; glow
sphere Yellow light; 0.26 0.12 0.26; front of Box; yellow
sphere Green light; 0.26 0.12 0.26; front of Box, down 0.34; green

## table | desk table = 0.75
cube Top; 1.6 0.9 0.06; at 0 0 0.73; brown; bevel 0.02
cylinder Leg; 0.08 0.08 0.7; at 0.7 0.36 0.35; dark brown; four corners

## round table | table ronde = 0.75
cylinder Top; 1.3 1.3 0.06; at 0 0 0.73; brown; bevel 0.02
cylinder Foot; 0.14 0.14 0.66; at 0 0 0.37; dark brown
cylinder Base; 0.6 0.6 0.06; on floor; dark brown

## chair | chaise = 0.95
cube Seat; 0.45 0.45 0.05; at 0 0 0.46; brown; bevel 0.015
cube Leg; 0.045 0.045 0.44; at 0.19 0.19 0.22; dark brown; four corners
cube Back; 0.45 0.04 0.2; at 0 0.21 0.86; brown; bevel 0.015
cube Post; 0.04 0.04 0.5; at 0.19 0.21 0.7; dark brown; both sides

## stool | tabouret = 0.65
cylinder Seat; 0.4 0.4 0.06; at 0 0 0.62; brown; bevel 0.02
cylinder Leg; 0.05 0.05 0.62; at 0.13 0.13 0.31; dark brown; four corners

## dining set | table with chairs | table and chairs | table with four chairs | table and four chairs | table with 4 chairs | table et chaises | table avec quatre chaises | table avec des chaises = 0.95
cube Top; 1.6 0.9 0.06; at 0 0 0.73; brown; bevel 0.02
cylinder Leg; 0.08 0.08 0.7; at 0.7 0.36 0.35; dark brown; four corners
cube Seat; 0.42 0.42 0.05; at 0.4 0.62 0.46; light brown; four corners
cube Back; 0.42 0.04 0.45; at 0.4 0.83 0.72; light brown; four corners
cube Chair leg; 0.045 0.045 0.44; at 0.23 0.8 0.22; dark brown; four corners
cube Chair leg; 0.045 0.045 0.44; at 0.57 0.8 0.22; dark brown; four corners
cube Chair leg; 0.045 0.045 0.44; at 0.23 0.45 0.22; dark brown; four corners
cube Chair leg; 0.045 0.045 0.44; at 0.57 0.45 0.22; dark brown; four corners

## desk | bureau = 0.76
cube Top; 1.5 0.7 0.05; at 0 0 0.74; light brown
cube Drawers; 0.4 0.64 0.7; at 0.52 0 0.36; white
cube Drawer; 0.34 0.04 0.18; at 0.52 -0.33 0.58; light grey; times 3 step 0 0 -0.22
sphere Knob; 0.04; at 0.52 -0.37 0.58; dark grey; times 3 step 0 0 -0.22
cube Side; 0.05 0.64 0.7; at -0.7 0 0.36; white

## sofa | couch | canape | canapé = 0.95
cube Seat; 1.9 0.85 0.3; at 0 0 0.32; dark blue; bevel 0.06
cube Back; 1.9 0.25 0.6; at 0 0.35 0.7; dark blue; bevel 0.08
cube Arm; 0.24 0.9 0.55; at 0.98 0 0.42; dark blue; bevel 0.08; both sides
cube Cushion; 0.86 0.62 0.16; at 0.44 -0.1 0.53; blue; bevel 0.06; both sides
cylinder Foot; 0.07 0.07 0.16; at 0.85 0.3 0.08; dark brown; four corners

## armchair | fauteuil = 1.05
cube Seat; 0.8 0.8 0.3; at 0 0 0.32; dark green; bevel 0.06
cube Back; 0.8 0.22 0.75; at 0 0.34 0.72; dark green; bevel 0.08
cube Arm; 0.2 0.8 0.5; at 0.46 0 0.4; dark green; bevel 0.08; both sides
cube Cushion; 0.66 0.58 0.15; at 0 -0.08 0.52; green; bevel 0.06
cylinder Foot; 0.06 0.06 0.17; at 0.38 0.3 0.08; dark brown; four corners

## bed | lit = 1.1
cube Frame; 1.7 2.1 0.3; at 0 0 0.25; brown; bevel 0.03
cube Mattress; 1.6 2 0.25; at 0 0 0.5; white; bevel 0.08
cube Blanket; 1.66 1.35 0.16; at 0 -0.34 0.59; blue; bevel 0.06
cube Pillow; 0.65 0.42 0.16; at 0.4 0.72 0.68; white; bevel 0.07; both sides
cube Headboard; 1.7 0.1 1.1; at 0 1.08 0.55; brown; bevel 0.03

## bookshelf | bookcase | shelf | bibliotheque | bibliothèque | etagere | étagère = 1.9
cube Side; 0.05 0.35 1.9; at 0.6 0 0.95; brown; both sides
cube Shelf; 1.2 0.35 0.04; at 0 0 0.05; brown; times 5 step 0 0 0.46
cube Back; 1.2 0.03 1.9; at 0 0.17 0.95; dark brown
cube Red book; 0.06 0.24 0.32; at -0.5 0 0.23; red; times 4 step 0.07 0 0
cube Blue book; 0.07 0.24 0.28; at -0.1 0 0.67; blue; times 5 step 0.085 0 0
cube Green book; 0.06 0.24 0.34; at -0.45 0 1.16; dark green; times 6 step 0.07 0 0
cube Yellow book; 0.08 0.24 0.3; at 0.1 0 1.6; orange; times 4 step 0.1 0 0

## lamp | table lamp | desk lamp | lampe = 0.45
cylinder Base; 0.26 0.26 0.04; on floor; gold
cylinder Pole; 0.03 0.03 0.36; on Base; gold
cone Shade; 0.44 0.44 0.3; at 0 0 0.5; beige; glow; tip 0.55

## tv | television | télévision | télé | monitor | screen | computer screen | écran | ecran = 0.9
cube Screen; 1.3 0.05 0.75; at 0 0 0.62; black; shiny; bevel 0.01
cube Picture; 1.24 0.01 0.69; front of Screen; dark blue; glow
cylinder Neck; 0.07 0.07 0.25; at 0 0 0.14; dark grey
cube Stand; 0.45 0.25 0.03; on floor; dark grey

## computer | pc | desktop computer | ordinateur = 0.55
cube Screen; 0.62 0.04 0.37; at 0 0.1 0.38; black; bevel 0.01
cube Picture; 0.58 0.01 0.33; front of Screen; light blue; glow
cylinder Neck; 0.05 0.05 0.2; at 0 0.12 0.12; dark grey
cube Stand; 0.24 0.18 0.02; at 0 0.12 0.01; dark grey
cube Keyboard; 0.44 0.14 0.025; at 0 -0.2 0.013; dark grey; bevel 0.008
sphere Mouse; 0.065 0.11 0.045; at 0.32 -0.2 0.018; dark grey
cube Tower; 0.2 0.44 0.45; at 0.55 0.1 0.225; black; bevel 0.015
sphere Light; 0.02; front of Tower, up 0.17; green; glow

## laptop | notebook computer | ordinateur portable = 0.24
cube Base; 0.36 0.25 0.02; at 0 0 0.01; light grey; metal; bevel 0.005
cube Screen; 0.36 0.015 0.24; at 0 0.15 0.13; light grey; metal; turn -14 0 0
cube Picture; 0.33 0.006 0.2; front of Screen; light blue; glow; turn -14 0 0
cube Keys; 0.31 0.12 0.006; at 0 0.03 0.022; black
cube Pad; 0.1 0.06 0.004; at 0 -0.075 0.021; grey

## phone | smartphone | telephone | téléphone = 0.15
cube Phone; 0.75 0.09 1.55; at 0 0 0.775; black; shiny; bevel 0.04
cube Picture; 0.68 0.01 1.42; front of Phone; light blue; glow
cylinder Lens; 0.13 0.13 0.03; back of Phone, left 0.2, up 0.55; dark grey; shiny
cylinder Lens; 0.13 0.13 0.03; back of Phone, left 0.2, up 0.35; dark grey; shiny

## mug | cup | coffee cup | tasse = 0.1
cylinder Mug; 0.8 0.8 0.9; on floor; white; shiny; bevel 0.04
cylinder Coffee; 0.68 0.68 0.02; at 0 0 0.9; dark brown; shiny
torus Handle; 0.55 0.55 0.13; at 0.46 0 0.46; white; shiny; turn 90 0 0

## bottle | bouteille = 0.32
cylinder Bottle; 0.6 0.6 1.2; on floor; dark green; glass; bevel 0.08
cone Shoulder; 0.58 0.58 0.75; at 0 0 1.48; dark green; glass
cylinder Neck; 0.2 0.2 0.7; at 0 0 1.75; dark green; glass
cylinder Cork; 0.15 0.15 0.18; on Neck; brown
cube Label; 0.36 0.62 0.45; at 0 0 0.6; beige

## glass | wine glass | verre | verre a vin | verre à vin = 0.2
cylinder Foot; 0.6 0.6 0.04; on floor; white; glass
cylinder Stem; 0.06 0.06 0.7; on Foot; white; glass
sphere Bowl; 0.75 0.75 0.95; at 0 0 1.15; white; glass
sphere Wine; 0.62 0.62 0.5; at 0 0 1; dark red; shiny

## vase | plant | potted plant | plante | plante en pot = 0.5
cone Pot; 0.6 0.6 0.5; at 0 0 0.25; orange; turn 180 0 0; tip 0.7
cylinder Earth; 0.52 0.52 0.04; at 0 0 0.5; dark brown
sphere Leaf; 0.16 0.5 0.95; at 0 0 0.98; green; turn 0 24 0; circle 6 radius 0.2
sphere Leaf; 0.14 0.4 1.05; at 0 0 1.08; light green

## candle | bougie = 0.2
cylinder Plate; 0.7 0.7 0.05; on floor; gold
cylinder Candle; 0.35 0.35 0.9; on Plate; beige
cylinder Wick; 0.03 0.03 0.12; on Candle; black
sphere Flame; 0.13 0.13 0.3; at 0 0 1.17; orange; glow

## book | livre = 0.04
cube Cover; 0.75 1.05 0.2; at 0 0 0.1; dark red; bevel 0.01
cube Pages; 0.73 1.01 0.15; at 0.02 0 0.1; white
cube Title; 0.42 0.12 0.01; at 0 0.2 0.202; gold

## pencil | crayon = 0.18
hexagon Pencil; 0.16 0.16 1.6; at 0 0 1.15; yellow
cone Wood; 0.155 0.155 0.3; at 0 0 0.2; beige; turn 180 0 0
cone Lead; 0.05 0.05 0.1; at 0 0 0.09; black; turn 180 0 0
cylinder Ring; 0.17 0.17 0.12; on Pencil; light grey; metal
cylinder Eraser; 0.15 0.15 0.14; on Ring; pink

## clock | horloge = 0.3
cylinder Rim; 1.2 1.2 0.14; at 0 0 0.6; dark grey; turn 90 0 0; metal
cylinder Face; 1.05 1.05 0.16; at 0 0 0.6; white; turn 90 0 0
cube Hour hand; 0.05 0.03 0.32; at 0 -0.1 0.74; black
cube Minute hand; 0.44 0.03 0.04; at 0.2 -0.1 0.6; black
sphere Pin; 0.08; at 0 -0.1 0.6; red
cube Mark; 0.04 0.02 0.12; at 0 -0.085 1.04; black
cube Mark; 0.04 0.02 0.12; at 0 -0.085 0.16; black
cube Mark; 0.12 0.02 0.04; at 0.44 -0.085 0.6; black; both sides

## car | voiture | automobile = 1.45
cube Body; 1.8 4.2 0.62; at 0 0 0.62; red; shiny; bevel 0.14
cube Cabin; 1.55 2.1 0.6; at 0 0.25 1.16; black; shiny; bevel 0.18
cube Roof; 1.4 1.5 0.08; at 0 0.25 1.46; red; shiny; bevel 0.03
cylinder Wheel; 0.7 0.7 0.26; at 0.84 1.3 0.35; black; turn 0 90 0; four corners
cylinder Rim; 0.4 0.4 0.28; at 0.85 1.3 0.35; light grey; metal; turn 0 90 0; four corners
sphere Headlight; 0.3 0.14 0.2; at 0.62 -2.08 0.68; yellow; glow; both sides
cube Tail light; 0.34 0.08 0.13; at 0.6 2.08 0.72; #FF3B30; glow; both sides
cube Bumper; 1.7 0.16 0.16; at 0 2.08 0.42; dark grey; bevel 0.04
cube Bumper; 1.7 0.16 0.16; at 0 -2.08 0.42; dark grey; bevel 0.04

## truck | lorry | camion = 3.2
cube Trailer; 2.2 4.6 2.2; at 0 1 2; white; bevel 0.05
cube Cab; 2.1 1.5 1.7; at 0 -2.2 1.5; blue; shiny; bevel 0.14
cube Windshield; 1.8 0.06 0.65; at 0 -2.95 1.85; black; shiny
cube Chassis; 1.6 6 0.3; at 0 0.2 0.75; dark grey
cylinder Wheel; 0.9 0.9 0.35; at 0.95 -2.1 0.45; black; turn 0 90 0; both sides
cylinder Wheel; 0.9 0.9 0.35; at 0.95 1.6 0.45; black; turn 0 90 0; both sides
cylinder Wheel; 0.9 0.9 0.35; at 0.95 2.65 0.45; black; turn 0 90 0; both sides
sphere Headlight; 0.3 0.14 0.24; at 0.75 -2.94 0.98; yellow; glow; both sides

## train | locomotive = 3.6
cube Frame; 1.6 5 0.3; at 0 0 0.75; black
cylinder Boiler; 1.3 1.3 3; at 0 -0.8 1.55; dark red; turn 90 0 0; shiny
cube Cab; 1.6 1.5 1.9; at 0 1.6 1.85; dark red; bevel 0.05
cube Roof; 1.8 1.8 0.1; on Cab; black
cylinder Chimney; 0.35 0.35 0.8; at 0 -1.8 2.45; black
cylinder Chimney top; 0.5 0.5 0.12; on Chimney; gold
dome Dome; 0.55 0.55 0.4; at 0 -0.6 2.3; gold
cylinder Wheel; 0.8 0.8 0.18; at 0.75 -1.6 0.45; black; turn 0 90 0; both sides
cylinder Wheel; 0.8 0.8 0.18; at 0.75 -0.6 0.45; black; turn 0 90 0; both sides
cylinder Wheel; 0.8 0.8 0.18; at 0.75 0.4 0.45; black; turn 0 90 0; both sides
cylinder Wheel; 0.8 0.8 0.18; at 0.75 1.6 0.45; black; turn 0 90 0; both sides
sphere Lamp; 0.36; at 0 -2.3 1.9; yellow; glow

## bicycle | bike | velo | vélo = 1
torus Wheel; 0.7 0.7 0.05; at 0 -0.55 0.35; black; turn 0 90 0; thin 0.04
torus Wheel; 0.7 0.7 0.05; at 0 0.55 0.35; black; turn 0 90 0; thin 0.04
cylinder Tube; 0.04 0.04 0.62; at 0 -0.12 0.72; red; turn 78 0 0
cylinder Tube; 0.04 0.04 0.62; at 0 -0.18 0.52; red; turn 125 0 0
cylinder Tube; 0.04 0.04 0.56; at 0 0.13 0.58; red; turn -12 0 0
cylinder Tube; 0.03 0.03 0.5; at 0 0.32 0.34; red; turn 88 0 0
cylinder Spoke; 0.012 0.012 0.66; at 0 -0.55 0.35; light grey; metal; turn 20 0 0
cylinder Spoke; 0.012 0.012 0.66; at 0 -0.55 0.35; light grey; metal; turn 80 0 0
cylinder Spoke; 0.012 0.012 0.66; at 0 -0.55 0.35; light grey; metal; turn 140 0 0
cylinder Spoke; 0.012 0.012 0.66; at 0 0.55 0.35; light grey; metal; turn 20 0 0
cylinder Spoke; 0.012 0.012 0.66; at 0 0.55 0.35; light grey; metal; turn 80 0 0
cylinder Spoke; 0.012 0.012 0.66; at 0 0.55 0.35; light grey; metal; turn 140 0 0
cylinder Fork; 0.04 0.04 0.62; at 0 -0.48 0.62; red; turn -18 0 0
cube Saddle; 0.14 0.26 0.05; at 0 0.2 0.88; black; bevel 0.02
cylinder Handlebar; 0.03 0.03 0.5; at 0 -0.4 0.94; black; turn 0 90 0
cylinder Crank; 0.16 0.16 0.03; at 0 0.06 0.32; dark grey; turn 0 90 0

## plane model | airplane | aeroplane | aircraft | jet | avion = 6
cylinder Body; 1 1 5; at 0 0 1.4; white; turn 90 0 0; bevel 0.3
dome Nose; 1 1 0.8; at 0 -2.85 1.4; white; turn 90 0 0
cube Wing; 6.4 1.1 0.1; at 0 0 1.25; light grey; bevel 0.04
cube Tail wing; 2.2 0.6 0.08; at 0 2.2 1.55; light grey; bevel 0.03
cube Tail; 0.1 0.8 1.2; at 0 2.2 2.2; blue; bevel 0.03
cylinder Engine; 0.4 0.4 0.9; at 1.5 -0.2 0.98; dark grey; turn 90 0 0; both sides
cube Window; 1.03 0.18 0.18; at 0 -1.4 1.58; dark blue; times 7 step 0 0.45 0
cube Cockpit; 0.66 0.3 0.24; at 0 -2.72 1.72; dark blue; shiny; bevel 0.05

## rocket | space rocket | fusee | fusée = 30
cylinder Body; 1 1 3; at 0 0 2; white; shiny
cone Nose; 1 1 1.3; on Body; red; shiny
cylinder Stripe; 1.02 1.02 0.2; at 0 0 3.1; red
cylinder Window rim; 0.5 0.5 0.1; front of Body, up 0.6; light grey; metal
sphere Window; 0.38 0.12 0.38; front of Body, up 0.6; light blue; shiny
cube Fin; 0.75 0.08 1; at 0 0 0.75; red; circle 4 radius 0.7
cone Engine; 0.9 0.9 0.8; at 0 0 0.35; dark grey; metal
sphere Flame; 0.45 0.45 0.9; at 0 0 -0.1; orange; glow

## boat | bateau = 6
sphere Hull; 1.5 4 1.6; at 0 0 0.6; brown
cube Cut off; 3 6 2; at 0 0 1.6; white
cut Hull; with Cut off
cube Deck; 1.1 2.9 0.05; at 0 0 0.6; light brown
cylinder Mast; 0.09 0.09 3; at 0 -0.2 2.1; dark brown
pyramid Sail; 0.04 1.7 2.3; at 0 0.75 2.1; white
pyramid Front sail; 0.04 1.1 1.8; at 0 -0.95 1.85; red
cube Flag; 0.03 0.4 0.2; at 0 0 3.5; blue

## ufo | flying saucer | soucoupe | ovni = 4
sphere Body; 3 3 0.8; at 0 0 1.6; light grey; metal
dome Dome; 1.3 1.3 0.7; at 0 0 2.2; light blue; glass
sphere Alien; 0.42 0.4 0.55; at 0 0 2.2; green
sphere Light; 0.2; at 0 0 1.42; yellow; glow; circle 10 radius 1.15
cone Beam; 1.6 1.6 1.4; at 0 0 0.6; light green; glass

## robot | android = 1.7
cube Body; 0.8 0.5 0.9; at 0 0 1.15; light grey; metal; bevel 0.06
cube Screen; 0.46 0.04 0.3; front of Body, up 0.14; dark blue
sphere Button; 0.08; front of Body, right 0.16, down 0.2; red; glow; both sides
cylinder Leg; 0.2 0.2 0.6; at 0.22 0 0.42; dark grey; both sides
cube Foot; 0.28 0.45 0.16; at 0.22 -0.06 0.08; light grey; metal; bevel 0.04; both sides
cylinder Neck; 0.18 0.18 0.12; on Body; dark grey
cube Head; 0.6 0.46 0.46; on Neck; light grey; metal; bevel 0.06
sphere Eye; 0.13; front of Head, right 0.14, up 0.06; light blue; glow; both sides
cube Mouth; 0.26 0.03 0.05; front of Head, down 0.12; black
sphere Shoulder; 0.24; at 0.47 0 1.45; dark grey; both sides
cylinder Arm; 0.13 0.13 0.65; at 0.55 0 1.08; dark grey; both sides
sphere Hand; 0.2; at 0.55 0 0.7; light grey; metal; both sides
cylinder Antenna; 0.03 0.03 0.25; on Head; dark grey
sphere Tip; 0.09; on Antenna; red; glow

## person | man | woman | human | character | people | guy | personne | homme | femme | personnage = 1.75
cube Body; 0.46 0.26 0.6; at 0 0 1.12; blue; bevel 0.08
cylinder Leg; 0.17 0.17 0.8; at 0.12 0 0.44; dark blue; both sides; bevel 0.04
cube Shoe; 0.17 0.3 0.1; at 0.12 -0.05 0.05; black; both sides; bevel 0.03
cylinder Arm; 0.12 0.12 0.58; at 0.31 0 1.1; blue; both sides; bevel 0.04; turn 0 -6 0
sphere Hand; 0.13; at 0.35 0 0.78; #E8B796; both sides
cylinder Neck; 0.12 0.12 0.12; at 0 0 1.46; #E8B796
sphere Head; 0.32 0.32 0.38; at 0 0 1.68; #E8B796
sphere Hair; 0.36 0.36 0.3; at 0 0.03 1.78; dark brown
sphere Eye; 0.045; front of Head, right 0.065, up 0.02; black; both sides
cube Mouth; 0.09 0.02 0.018; front of Head, down 0.09; dark red

## knight | chevalier | soldier = 1.95
cube Body; 0.5 0.32 0.62; at 0 0 1.12; light grey; metal; bevel 0.08
cylinder Leg; 0.19 0.19 0.8; at 0.13 0 0.44; grey; metal; both sides
cube Shoe; 0.19 0.32 0.12; at 0.13 -0.05 0.06; dark grey; metal; both sides; bevel 0.03
sphere Shoulder; 0.24; at 0.32 0 1.36; light grey; metal; both sides
cylinder Arm; 0.13 0.13 0.55; at 0.35 0 1.08; grey; metal; both sides
sphere Helmet; 0.4 0.4 0.46; at 0 0 1.68; light grey; metal
cube Visor; 0.28 0.06 0.05; front of Helmet, up 0.02; black
cone Plume; 0.12 0.12 0.35; at 0 0.03 2; red
cube Cross; 0.07 0.03 0.32; front of Body; red
cube Cross; 0.26 0.03 0.07; front of Body, up 0.04; red
cube Blade; 0.07 0.02 0.95; at 0.4 -0.12 1.3; light grey; metal
cube Guard; 0.24 0.05 0.05; at 0.4 -0.12 0.82; gold
hexagon Shield; 0.5 0.65 0.07; at -0.42 -0.2 1.05; blue; turn 90 0 0

## dog | chien | puppy = 0.75
cube Body; 0.36 0.9 0.38; at 0 0 0.6; brown; bevel 0.12
cylinder Leg; 0.12 0.12 0.45; at 0.12 0.33 0.22; brown; four corners
sphere Head; 0.42 0.44 0.4; at 0 -0.56 0.95; brown
cube Snout; 0.2 0.26 0.16; at 0 -0.8 0.88; light brown; bevel 0.05
sphere Nose; 0.09; at 0 -0.93 0.93; black
sphere Eye; 0.06; at 0.1 -0.74 1.02; black; both sides
sphere Ear; 0.09 0.18 0.32; at 0.21 -0.52 0.94; dark brown; both sides
cylinder Neck; 0.24 0.24 0.35; at 0 -0.4 0.78; brown; turn 30 0 0
cylinder Tail; 0.08 0.08 0.42; at 0 0.52 0.86; brown; turn -35 0 0
torus Collar; 0.32 0.32 0.06; at 0 -0.44 0.8; red; turn 30 0 0; thin 0.09

## cat | chat | kitten = 0.45
cube Body; 0.3 0.75 0.32; at 0 0 0.5; orange; bevel 0.12
cylinder Leg; 0.09 0.09 0.38; at 0.1 0.26 0.19; orange; four corners
sphere Head; 0.4 0.36 0.36; at 0 -0.46 0.82; orange
cone Ear; 0.14 0.08 0.18; at 0.12 -0.44 1.02; orange; both sides
sphere Eye; 0.08 0.05 0.09; front of Head, right 0.09, up 0.04; green; both sides
sphere Nose; 0.05; front of Head, down 0.03; pink
cylinder Whisker; 0.008 0.008 0.24; at 0.16 -0.62 0.78; white; turn 0 90 0; both sides
cylinder Tail; 0.07 0.07 0.6; at 0 0.44 0.82; orange; turn -20 0 0

## rabbit | bunny | lapin = 0.35
sphere Body; 0.6 0.7 0.7; at 0 0.05 0.36; white
sphere Head; 0.42 0.42 0.4; at 0 -0.25 0.82; white
sphere Ear; 0.11 0.08 0.5; at 0.1 -0.2 1.2; white; both sides; turn 0 8 0
sphere Inner ear; 0.06 0.05 0.36; at 0.1 -0.24 1.2; pink; both sides; turn 0 8 0
sphere Eye; 0.06; front of Head, right 0.1, up 0.04; black; both sides
sphere Nose; 0.06; front of Head, down 0.04; pink
sphere Foot; 0.18 0.34 0.12; at 0.18 -0.25 0.06; white; both sides
sphere Tail; 0.2; at 0 0.42 0.3; white

## bear | teddy | teddy bear | ours | nounours | ours en peluche = 0.4
sphere Body; 0.75 0.65 0.8; at 0 0 0.45; brown
sphere Belly; 0.48 0.3 0.5; front of Body; light brown
sphere Head; 0.6 0.55 0.52; at 0 -0.05 1.02; brown
sphere Ear; 0.2 0.1 0.2; at 0.22 -0.02 1.26; brown; both sides
sphere Snout; 0.26 0.2 0.2; front of Head, down 0.07; light brown
sphere Nose; 0.08; at 0 -0.47 0.99; black
sphere Eye; 0.06; front of Head, right 0.11, up 0.06; black; both sides
sphere Arm; 0.22 0.22 0.45; at 0.42 -0.08 0.6; brown; both sides; turn 0 -30 0
sphere Leg; 0.28 0.45 0.28; at 0.27 -0.3 0.16; brown; both sides

## duck | canard | rubber duck = 0.3
sphere Body; 0.8 1.1 0.65; at 0 0 0.33; yellow
sphere Head; 0.5; at 0 -0.35 0.85; yellow
cone Beak; 0.22 0.12 0.28; front of Head, down 0.03; orange
sphere Eye; 0.07; front of Head, right 0.11, up 0.08; black; both sides
sphere Wing; 0.14 0.6 0.35; at 0.38 0.08 0.4; orange; both sides
cone Tail; 0.35 0.2 0.35; at 0 0.52 0.55; yellow; turn -50 0 0

## fish | poisson = 0.15
sphere Body; 0.35 1.2 0.7; at 0 0 0.6; orange
pyramid Tail; 0.06 0.6 0.5; at 0 0.72 0.6; orange; turn 90 0 0
sphere Stripe; 0.37 0.12 0.66; at 0 -0.15 0.6; white
sphere Eye; 0.1; at 0.12 -0.42 0.7; black; both sides
cone Fin; 0.05 0.5 0.3; at 0 0.05 1; dark red
cone Side fin; 0.05 0.24 0.26; at 0.22 0 0.5; dark red; turn 0 110 0; both sides

## ghost | fantome | fantôme = 1.5
cylinder Body; 0.9 0.9 0.9; at 0 0 0.65; white
sphere Head; 0.9; at 0 0 1.1; white
cone Hem; 0.3 0.3 0.4; at 0 0 0.16; white; turn 180 0 0; circle 7 radius 0.31
sphere Eye; 0.14 0.1 0.2; at 0.16 -0.42 1.16; black; both sides
sphere Mouth; 0.16 0.1 0.22; at 0 -0.44 0.88; black
sphere Arm; 0.2 0.34 0.2; at 0.45 -0.14 0.85; white; both sides

## sword | epee | épée = 1.1
cube Blade; 0.14 0.03 1.4; at 0 0 1.25; light grey; metal
pyramid Point; 0.14 0.03 0.2; on Blade; light grey; metal
cube Guard; 0.5 0.08 0.08; at 0 0 0.53; gold; bevel 0.02
cylinder Grip; 0.08 0.08 0.36; at 0 0 0.32; dark brown
sphere Pommel; 0.13; at 0 0 0.1; gold

## shield | bouclier = 0.8
hexagon Shield; 1.1 1.4 0.1; at 0 0 0.7; blue; turn 90 0 0; bevel 0.02
hexagon Rim; 1.22 1.52 0.06; at 0 0.03 0.7; light grey; metal; turn 90 0 0
sphere Boss; 0.34 0.2 0.34; at 0 -0.06 0.7; gold
cube Band; 0.12 0.03 1.25; at 0 -0.05 0.7; gold
cube Band; 0.95 0.03 0.12; at 0 -0.05 0.7; gold

## axe | hache = 0.7
cylinder Handle; 0.08 0.08 1.4; on floor; brown
cylinder Head; 0.6 0.6 0.07; at 0.14 0 1.2; light grey; metal; turn 90 0 0
cube Neck; 0.2 0.12 0.24; at 0 0 1.2; dark grey; metal

## hammer | marteau = 0.35
cylinder Handle; 0.1 0.1 1.2; on floor; brown
cylinder Head; 0.3 0.3 0.62; at 0 0 1.25; dark grey; metal; turn 0 90 0; bevel 0.03

## chest | treasure chest | coffre | coffre au tresor | coffre au trésor = 0.55
cube Box; 1.1 0.7 0.5; at 0 0 0.25; brown; bevel 0.02
cylinder Lid; 0.7 0.7 1.1; at 0 0 0.5; brown; turn 0 90 0
cube Band; 0.1 0.74 0.52; at 0.38 0 0.26; gold; both sides
cylinder Band; 0.74 0.74 0.1; at 0.38 0 0.5; gold; turn 0 90 0; both sides
cube Lock; 0.18 0.06 0.2; at 0 -0.37 0.46; gold
sphere Keyhole; 0.05; at 0 -0.4 0.46; black

## crate | wooden crate | wooden box | caisse = 0.6
cube Crate; 1 1 1; on floor; light brown
cube Edge; 0.1 0.1 1.04; at 0.48 0.48 0.52; brown; four corners
cube Edge; 1.04 0.1 0.1; at 0 0.48 0.05; brown; four corners
cube Edge; 1.04 0.1 0.1; at 0 0.48 0.99; brown; four corners
cube Edge; 0.1 1.04 0.1; at 0.48 0 0.05; brown; both sides
cube Edge; 0.1 1.04 0.1; at 0.48 0 0.99; brown; both sides

## barrel | tonneau | baril = 0.95
sphere Barrel; 1 1 1.9; at 0 0 0.6; brown
cube Lower cut; 2 2 1; at 0 0 -0.5; white
cube Upper cut; 2 2 1; at 0 0 1.7; white
cut Barrel; with Lower cut
cut Barrel; with Upper cut
torus Ring; 0.99 0.99 0.07; at 0 0 0.35; dark grey; metal; thin 0.03
torus Ring; 0.99 0.99 0.07; at 0 0 0.85; dark grey; metal; thin 0.03

## coin | piece | pièce | gold coin = 0.03
cylinder Coin; 1 1 0.12; at 0 0 0.5; gold; turn 90 0 0; bevel 0.02
star Star; 0.6 0.6 0.2; at 0 0 0.5; gold; turn 90 0 0
torus Edge; 1 1 0.17; at 0 0 0.5; gold; turn 90 0 0; thin 0.05

## crystal | jewel | cristal = 0.3
cone Crystal; 0.9 0.9 0.9; at 0 0 0.45; light blue; glass; turn 180 0 0; sides 8
cone Crown; 0.9 0.9 0.6; at 0 0 1.2; light blue; glass; sides 8

## key | cle | clé | clef = 0.07
torus Ring; 0.5 0.5 0.09; at 0 0 1.25; gold; turn 90 0 0
cylinder Shaft; 0.09 0.09 1; at 0 0 0.52; gold
cube Tooth; 0.2 0.08 0.09; at 0.12 0 0.08; gold
cube Tooth; 0.16 0.08 0.09; at 0.1 0 0.26; gold

## torch | torche = 0.5
cylinder Handle; 0.12 0.12 0.9; on floor; brown
cylinder Cloth; 0.2 0.2 0.26; at 0 0 0.95; dark brown
sphere Flame; 0.32 0.32 0.6; at 0 0 1.3; orange; glow
sphere Inner flame; 0.36 0.36 0.35; at 0 0 1.16; yellow; glow

## campfire | fire | feu | feu de camp = 0.6
cylinder Log; 0.14 0.14 1.1; at 0 0 0.12; brown; turn 80 0 0; circle 6 radius 0.05
sphere Flame; 0.5 0.5 1; at 0 0 0.55; orange; glow
sphere Inner flame; 0.3 0.3 0.6; at 0.12 -0.18 0.42; yellow; glow
sphere Side flame; 0.3 0.3 0.6; at -0.2 0.05 0.42; red; glow
icosphere Stone; 0.26 0.26 0.2; at 0 0 0.08; grey; circle 10 radius 0.75

## potion | magic potion = 0.2
sphere Bottle; 0.8; at 0 0 0.4; light blue; glass
sphere Liquid; 0.66 0.66 0.5; at 0 0 0.32; purple; glow
cylinder Neck; 0.24 0.24 0.35; at 0 0 0.9; light blue; glass
cylinder Cork; 0.2 0.2 0.18; on Neck; brown

## dice | die | dé = 0.03
cube Dice; 1 1 1; on floor; white; bevel 0.12
cylinder Dot; 0.18 0.18 0.02; front of Dice; black
cylinder Dot; 0.18 0.18 0.02; right of Dice, right 0.24, up 0.24; black
cylinder Dot; 0.18 0.18 0.02; right of Dice; black
cylinder Dot; 0.18 0.18 0.02; right of Dice, left 0.24, down 0.24; black
cylinder Dot; 0.18 0.18 0.02; top of Dice, right 0.24, up 0.24; black
cylinder Dot; 0.18 0.18 0.02; top of Dice, left 0.24, up 0.24; black
cylinder Dot; 0.18 0.18 0.02; top of Dice, right 0.24, down 0.24; black
cylinder Dot; 0.18 0.18 0.02; top of Dice, left 0.24, down 0.24; black
cylinder Dot; 0.18 0.18 0.02; top of Dice; black

## pawn | chess piece | chess pawn | pion = 0.06
cylinder Base; 0.7 0.7 0.14; on floor; white; bevel 0.04
cylinder Step; 0.54 0.54 0.12; on Base; white; bevel 0.03
cone Body; 0.5 0.5 0.85; at 0 0 0.66; white; tip 0.45
cylinder Collar; 0.42 0.42 0.07; at 0 0 1.05; white; bevel 0.02
sphere Head; 0.42; at 0 0 1.27; white

## cake | birthday cake | gateau | gâteau = 0.3
cylinder Plate; 1.7 1.7 0.05; on floor; light grey
cylinder Cake; 1.4 1.4 0.5; on Plate; brown; bevel 0.03
cylinder Cream; 1.44 1.44 0.14; on Cake; pink; bevel 0.05
cylinder Upper cake; 0.85 0.85 0.4; on Cream; brown; bevel 0.03
cylinder Upper cream; 0.89 0.89 0.12; on Upper cake; pink; bevel 0.04
sphere Cherry; 0.15; at 0 0 0.76; red; shiny; circle 8 radius 0.57
cylinder Candle; 0.05 0.05 0.28; at 0 0 1.33; light blue; circle 5 radius 0.26
sphere Flame; 0.07 0.07 0.13; at 0 0 1.52; yellow; glow; circle 5 radius 0.26

## ice cream | glace | cornet = 0.2
cone Cone; 0.6 0.6 1.3; at 0 0 0.65; light brown; turn 180 0 0
sphere Scoop; 0.68; at 0 0 1.45; pink
sphere Upper scoop; 0.56; at 0 0 1.9; beige
sphere Cherry; 0.17; at 0 0 2.23; red; shiny

## burger | hamburger = 0.1
cylinder Lower bun; 1.2 1.2 0.22; on floor; light brown; bevel 0.07
cylinder Meat; 1.24 1.24 0.18; on Lower bun; dark brown; bevel 0.05
cube Cheese; 1.05 1.05 0.04; on Meat; yellow; turn 0 0 20
cylinder Tomato; 1.1 1.1 0.09; on Cheese; red
cylinder Salad; 1.34 1.34 0.06; on Tomato; green
dome Upper bun; 1.2 1.2 0.5; on Salad; light brown
sphere Seed; 0.07 0.05 0.03; at 0 0 1.03; beige; circle 6 radius 0.28

## pizza = 0.04
cylinder Crust; 2 2 0.1; on floor; light brown; bevel 0.03
cylinder Cheese; 1.8 1.8 0.04; at 0 0 0.11; yellow
torus Edge; 2 2 0.18; at 0 0 0.09; light brown; thin 0.05
cylinder Salami; 0.36 0.36 0.03; at 0 0 0.14; dark red; circle 6 radius 0.62
cylinder Salami; 0.32 0.32 0.03; at 0 0 0.14; dark red
sphere Olive; 0.1 0.1 0.06; at 0 0 0.15; black; circle 5 radius 0.32

## donut with sprinkles | iced donut | glazed donut = 0.05
torus Donut; 1.4 1.4 0.44; at 0 0 0.22; light brown
torus Icing; 1.36 1.36 0.4; at 0 0 0.27; pink; shiny
cylinder Red sprinkle; 0.04 0.04 0.14; at 0 0 0.47; red; turn 90 0 30; circle 9 radius 0.5
cylinder Blue sprinkle; 0.04 0.04 0.14; at 0 0 0.45; blue; turn 90 0 80; circle 8 radius 0.4
cylinder Yellow sprinkle; 0.04 0.04 0.14; at 0 0 0.45; yellow; turn 90 0 120; circle 7 radius 0.57

## apple | pomme = 0.09
sphere Apple; 1 1 0.9; at 0 0 0.45; red; shiny
cylinder Stem; 0.06 0.06 0.25; at 0 0 0.98; dark brown; turn 0 12 0
sphere Leaf; 0.36 0.18 0.04; at 0.2 0 1.02; green; turn 0 -20 0

## carrot | carotte = 0.22
cone Carrot; 0.5 0.5 1.6; at 0 0 0.8; orange; turn 180 0 0
cone Leaf; 0.12 0.12 0.6; at 0 0 1.85; green; turn 0 14 0; circle 5 radius 0.08

## gift | present | cadeau = 0.35
cube Box; 1 1 0.75; on floor; red
cube Lid; 1.08 1.08 0.2; on Box; red
cube Ribbon; 0.16 1.1 0.97; at 0 0 0.485; gold
cube Ribbon; 1.1 0.16 0.97; at 0 0 0.485; gold
torus Bow; 0.4 0.26 0.1; at 0.2 0 1.06; gold; turn 0 -30 0; both sides
sphere Knot; 0.14; at 0 0 1; gold

## balloon | ballon | ballon de fete = 1.8
sphere Balloon; 0.9 0.9 1.1; at 0 0 2.2; red; shiny
cone Knot; 0.12 0.12 0.12; at 0 0 1.62; red
cylinder String; 0.015 0.015 1.6; at 0 0 0.8; white

## hot air balloon | montgolfiere | montgolfière = 18
sphere Balloon; 3 3 3.4; at 0 0 4; red
sphere Stripe; 3.02 1.1 3.42; at 0 0 4; yellow
cylinder Collar; 0.9 0.9 0.4; at 0 0 2.3; yellow
cylinder Rope; 0.03 0.03 1.5; at 0.32 0.32 1.5; dark brown; four corners
cube Basket; 0.8 0.8 0.65; at 0 0 0.45; brown; bevel 0.04

## solar system | systeme solaire | système solaire = 4
sphere Sun; 2.4; at 0 0 0; yellow; glow
sphere Mercury; 0.26; at 1.9 0 0; grey
sphere Venus; 0.42; at 0.9 2.5 0; orange
sphere Earth; 0.46; at -2.9 1.7 0; blue
sphere Moon; 0.13; at -3.3 1.5 0.15; light grey
sphere Mars; 0.34; at -2.6 -3.1 0; dark red
sphere Jupiter; 1.1; at 3.4 -4 0; light brown
sphere Saturn; 0.85; at 5.3 3.4 0; beige
tube Rings; 1.7 1.7 0.03; at 5.3 3.4 0; light brown; turn 20 0 0
sphere Uranus; 0.6; at -5 5 0; turquoise
sphere Neptune; 0.6; at -7.4 -2.4 0; dark blue

## planet | planete | planète | saturn | saturne = 3
sphere Planet; 2; at 0 0 1.4; orange
tube Rings; 3.6 3.6 0.05; at 0 0 1.4; light brown; turn 20 10 0
sphere Moon; 0.36; at 1.9 -0.8 2.3; light grey

## crown | couronne = 0.16
tube Band; 1.2 1.2 0.35; at 0 0 0.175; gold
cone Point; 0.14 0.32 0.45; at 0 0 0.52; gold; circle 8 radius 0.53
sphere Pearl; 0.11; at 0 0 0.76; red; shiny; circle 8 radius 0.53
sphere Jewel; 0.12 0.16 0.16; at 0 0 0.17; blue; shiny; circle 8 radius 0.58

## hat | top hat | chapeau = 0.2
cylinder Brim; 1.2 1.2 0.06; on floor; black
cylinder Hat; 0.72 0.72 0.75; on Brim; black
cylinder Band; 0.74 0.74 0.13; at 0 0 0.13; red

## wizard hat | witch hat | chapeau de sorcier | party hat = 0.4
cylinder Brim; 1.4 1.4 0.05; on floor; dark blue
cone Hat; 0.85 0.85 1.4; on Brim; dark blue
torus Band; 0.88 0.88 0.12; at 0 0 0.11; gold
star Star; 0.2 0.2 0.05; at 0 -0.32 0.45; gold; turn 74 0 0

## trophy | trophee | trophée = 0.4
cube Base; 0.7 0.7 0.25; on floor; black
cylinder Foot; 0.4 0.4 0.08; on Base; gold
cylinder Stem; 0.12 0.12 0.35; on Foot; gold
sphere Bowl; 0.8 0.8 0.9; at 0 0 1; gold
cylinder Rim; 0.8 0.8 0.32; at 0 0 1.2; gold; bevel 0.03
torus Handle; 0.36 0.45 0.09; at 0.46 0 1.12; gold; turn 90 0 0; both sides
star Star; 0.3 0.3 0.06; at 0 -0.42 1.12; white; turn 90 0 0

## umbrella | parasol | parapluie = 2.4
dome Umbrella; 2.2 2.2 0.7; at 0 0 2.2; red
cylinder Pole; 0.06 0.06 2.4; on floor; light grey; metal
cone Tip; 0.08 0.08 0.2; at 0 0 2.62; light grey; metal

## glasses | sunglasses | lunettes = 0.06
torus Rim; 0.62 0.62 0.07; at 0.36 0 0.4; black; turn 90 0 0; both sides; thin 0.06
cylinder Lens; 0.56 0.56 0.03; at 0.36 0 0.4; dark grey; shiny; turn 90 0 0; both sides
cylinder Nose bar; 0.06 0.06 0.2; at 0 0 0.45; black; turn 0 90 0
cube Arm; 0.04 0.9 0.06; at 0.66 0.45 0.45; black; both sides

## heart balloon | big heart = 0.5
heart Heart; 1.6 1.6 0.6; at 0 0 1; red; shiny; turn 90 0 0; bevel 0.15

## gear | cog | engrenage | roue dentee | roue dentée = 0.3
gear Gear; 1.5 1.5 0.3; at 0 0 0.9; grey; metal; turn 90 0 0
cylinder Hole; 0.45 0.45 1; at 0 0 0.9; grey; turn 90 0 0
cut Gear; with Hole

## wheel | tire | tyre | roue | pneu = 0.65
torus Tire; 1.4 1.4 0.4; at 0 0 0.7; black; turn 0 90 0
cylinder Rim; 0.75 0.75 0.24; at 0 0 0.7; light grey; metal; turn 0 90 0
cylinder Hub; 0.24 0.24 0.3; at 0 0 0.7; dark grey; metal; turn 0 90 0

## football | soccer ball | ballon de foot = 0.22
sphere Ball; 1; at 0 0 0.5; white; shiny
hexagon Patch; 0.34 0.34 0.05; front of Ball; black
hexagon Patch; 0.34 0.34 0.05; top of Ball; black
hexagon Patch; 0.34 0.34 0.05; right of Ball; black; both sides
hexagon Patch; 0.34 0.34 0.05; back of Ball; black

## swimming pool | pool | piscine = 0.4
cube Edge; 5 3.2 0.3; at 0 0 0.15; light grey
cube Water; 4.4 2.6 0.32; at 0 0 0.16; turquoise; shiny
cylinder Ladder; 0.05 0.05 0.8; at 2.1 0.25 0.6; light grey; metal
cylinder Ladder; 0.05 0.05 0.8; at 2.1 -0.25 0.6; light grey; metal
cylinder Rung; 0.04 0.04 0.5; at 2.1 0 0.7; light grey; metal; turn 90 0 0

## grass | lawn | ground | pelouse | herbe | sol = 0
plane Ground; 20 20 0; at 0 0 0; green; matte

## horse | cheval | pony = 2.1
cube Body; 0.5 1.5 0.6; at 0 0 1.15; brown; bevel 0.18
cylinder Leg; 0.15 0.15 0.9; at 0.16 0.58 0.45; brown; four corners
cube Hoof; 0.16 0.18 0.12; at 0.16 0.58 0.06; black; four corners
cylinder Neck; 0.32 0.36 0.85; at 0 -0.82 1.6; brown; turn 32 0 0
cube Head; 0.26 0.62 0.28; at 0 -1.2 1.98; brown; bevel 0.08; turn 22 0 0
cube Muzzle; 0.22 0.2 0.2; at 0 -1.46 1.86; dark brown; bevel 0.06
cone Ear; 0.08 0.08 0.18; at 0.08 -0.96 2.22; brown; both sides
sphere Eye; 0.07; at 0.13 -1.16 2.06; black; both sides
cube Mane; 0.08 0.24 0.85; at 0 -0.68 1.72; black; turn 32 0 0; bevel 0.03
cylinder Tail; 0.13 0.13 0.8; at 0 0.86 1.05; black; turn 18 0 0

## unicorn | licorne = 2.2
cube Body; 0.5 1.5 0.6; at 0 0 1.15; white; bevel 0.18
cylinder Leg; 0.15 0.15 0.9; at 0.16 0.58 0.45; white; four corners
cube Hoof; 0.16 0.18 0.12; at 0.16 0.58 0.06; gold; four corners
cylinder Neck; 0.32 0.36 0.85; at 0 -0.82 1.6; white; turn 32 0 0
cube Head; 0.26 0.62 0.28; at 0 -1.2 1.98; white; bevel 0.08; turn 22 0 0
cone Horn; 0.09 0.09 0.5; at 0 -1.22 2.35; gold; turn 20 0 0
cone Ear; 0.08 0.08 0.18; at 0.08 -0.96 2.22; white; both sides
sphere Eye; 0.07; at 0.13 -1.16 2.06; black; both sides
cube Mane; 0.08 0.24 0.85; at 0 -0.68 1.72; pink; turn 32 0 0; bevel 0.03
cylinder Tail; 0.13 0.13 0.8; at 0 0.86 1.05; purple; turn 18 0 0

## cow | vache | bull | taureau = 1.6
cube Body; 0.65 1.5 0.7; at 0 0 1; white; bevel 0.15
sphere Spot; 0.12 0.5 0.4; at 0.3 0.25 1.1; black
sphere Spot; 0.12 0.4 0.35; at -0.3 -0.25 1.05; black
sphere Spot; 0.4 0.45 0.12; at 0.05 0.1 1.33; black
cylinder Leg; 0.17 0.17 0.7; at 0.2 0.55 0.35; white; four corners
cube Hoof; 0.18 0.19 0.12; at 0.2 0.55 0.06; black; four corners
cube Head; 0.38 0.45 0.4; at 0 -0.95 1.38; white; bevel 0.08
cube Muzzle; 0.32 0.16 0.22; at 0 -1.2 1.28; pink; bevel 0.05
sphere Eye; 0.08; at 0.15 -1.16 1.48; black; both sides
cone Horn; 0.09 0.09 0.24; at 0.15 -0.9 1.68; beige; both sides
sphere Ear; 0.28 0.08 0.14; at 0.3 -0.86 1.48; black; both sides
sphere Udder; 0.3 0.3 0.2; at 0 0.35 0.62; pink
cylinder Tail; 0.05 0.05 0.7; at 0 0.78 1; white; turn 10 0 0

## pig | cochon = 0.8
sphere Body; 0.75 1.2 0.72; at 0 0 0.58; pink
cylinder Leg; 0.16 0.16 0.35; at 0.2 0.32 0.17; pink; four corners
sphere Head; 0.55 0.5 0.5; at 0 -0.6 0.74; pink
cylinder Snout; 0.24 0.24 0.14; front of Head, down 0.03; #F48FB1
sphere Nostril; 0.05; at 0.05 -0.96 0.72; dark red; both sides
sphere Eye; 0.06; front of Head, right 0.13, up 0.1; black; both sides
cone Ear; 0.16 0.08 0.18; at 0.17 -0.56 1; pink; both sides
torus Tail; 0.16 0.16 0.05; at 0 0.62 0.72; pink; turn 0 90 0; thin 0.1

## sheep | mouton | lamb | agneau = 1
sphere Wool; 0.85 1.15 0.8; at 0 0 0.75; white
sphere Wool; 0.6; at 0.15 0.3 0.95; white
sphere Wool; 0.6; at -0.15 -0.15 1; white
cylinder Leg; 0.11 0.11 0.42; at 0.2 0.3 0.21; black; four corners
sphere Head; 0.34 0.44 0.38; at 0 -0.65 0.92; black
sphere Hair; 0.32 0.3 0.22; at 0 -0.58 1.12; white
sphere Eye; 0.07; front of Head, right 0.09, up 0.05; white; both sides
sphere Ear; 0.22 0.07 0.1; at 0.24 -0.6 0.95; black; both sides

## elephant | éléphant = 3
sphere Body; 1.6 2.3 1.6; at 0 0 1.6; grey
cylinder Leg; 0.45 0.45 1.1; at 0.42 0.6 0.55; grey; four corners
sphere Head; 1 1 1; at 0 -1.35 2.05; grey
sphere Ear; 0.85 0.14 1; at 0.72 -1.15 2.1; dark grey; both sides; turn 0 0 -20
cylinder Trunk; 0.28 0.28 0.9; at 0 -1.86 1.55; grey; turn -12 0 0
cylinder Trunk end; 0.2 0.2 0.7; at 0 -1.98 0.85; grey; turn 14 0 0
cone Tusk; 0.12 0.12 0.6; at 0.24 -1.95 1.6; white; turn 110 0 0; both sides
sphere Eye; 0.1; front of Head, right 0.27, up 0.14; black; both sides
cylinder Tail; 0.07 0.07 0.8; at 0 1.15 1.55; dark grey; turn 14 0 0

## giraffe | girafe = 4.7
cube Body; 0.7 1.5 0.8; at 0 0 2.05; #E0A94B; bevel 0.2
cylinder Leg; 0.17 0.17 1.7; at 0.22 0.55 0.85; #E0A94B; four corners
cube Hoof; 0.19 0.21 0.14; at 0.22 0.55 0.07; dark brown; four corners
cylinder Neck; 0.32 0.32 2.1; at 0 -0.92 3.25; #E0A94B; turn 16 0 0
cube Head; 0.3 0.62 0.3; at 0 -1.4 4.3; #E0A94B; bevel 0.08; turn 12 0 0
cube Muzzle; 0.24 0.2 0.2; at 0 -1.7 4.22; light brown; bevel 0.05
cylinder Horn; 0.05 0.05 0.24; at 0.07 -1.22 4.55; dark brown; both sides
sphere Horn tip; 0.09; at 0.07 -1.22 4.68; dark brown; both sides
sphere Eye; 0.09; at 0.16 -1.42 4.38; black; both sides
sphere Ear; 0.26 0.07 0.12; at 0.24 -1.16 4.4; #E0A94B; both sides
sphere Spot; 0.1 0.3 0.26; at 0.33 0.4 2.1; brown; four corners
sphere Spot; 0.1 0.32 0.24; at 0.34 0 2.24; brown; both sides
sphere Spot; 0.1 0.18 0.2; at 0.14 -0.82 2.9; brown; both sides
sphere Spot; 0.1 0.18 0.2; at 0.14 -0.98 3.4; brown; both sides
sphere Spot; 0.1 0.16 0.18; at 0.14 -1.1 3.85; brown; both sides
cylinder Tail; 0.05 0.05 0.8; at 0 0.84 1.85; dark brown; turn 14 0 0

## lion = 1.2
cube Body; 0.48 1.2 0.5; at 0 0 0.8; #D9A04A; bevel 0.15
cylinder Leg; 0.16 0.16 0.58; at 0.15 0.45 0.29; #D9A04A; four corners
sphere Mane; 0.95 0.5 0.95; at 0 -0.62 1.1; brown
sphere Head; 0.55 0.5 0.52; at 0 -0.82 1.1; #D9A04A
sphere Muzzle; 0.26 0.2 0.2; front of Head, down 0.08; beige
sphere Nose; 0.1 0.08 0.07; at 0 -1.2 1.08; dark brown
sphere Eye; 0.07; front of Head, right 0.12, up 0.08; black; both sides
sphere Ear; 0.16 0.08 0.16; at 0.25 -0.7 1.45; #D9A04A; both sides
cylinder Tail; 0.06 0.06 0.8; at 0 0.72 0.92; #D9A04A; turn -30 0 0
sphere Tail tip; 0.16 0.16 0.22; at 0 0.95 1.28; brown

## penguin | pingouin | manchot = 0.8
sphere Body; 0.7 0.62 1; at 0 0 0.52; black
sphere Belly; 0.54 0.3 0.78; at 0 -0.19 0.48; white
sphere Head; 0.48; at 0 -0.02 1.1; black
sphere Face; 0.34 0.2 0.3; at 0 -0.17 1.08; white
cone Beak; 0.12 0.12 0.2; at 0 -0.33 1.05; orange; turn 90 0 0
sphere Eye; 0.06; at 0.09 -0.24 1.17; black; both sides
sphere Wing; 0.12 0.3 0.62; at 0.38 0 0.62; black; both sides; turn 0 -16 0
sphere Foot; 0.22 0.32 0.09; at 0.16 -0.16 0.04; orange; both sides

## chicken | hen | poule | rooster | coq = 0.45
sphere Body; 0.55 0.75 0.55; at 0 0 0.5; white
sphere Head; 0.3; at 0 -0.36 0.9; white
cylinder Neck; 0.2 0.2 0.3; at 0 -0.3 0.74; white; turn 20 0 0
cone Beak; 0.08 0.08 0.14; at 0 -0.54 0.89; orange; turn 90 0 0
cube Comb; 0.04 0.2 0.12; at 0 -0.35 1.07; red; bevel 0.015
sphere Wattle; 0.06 0.05 0.1; at 0 -0.5 0.79; red
sphere Eye; 0.05; at 0.1 -0.45 0.94; black; both sides
sphere Wing; 0.1 0.45 0.3; at 0.27 0.02 0.52; light grey; both sides
cone Tail; 0.12 0.25 0.4; at 0 0.4 0.72; white; turn -40 0 0
cylinder Leg; 0.04 0.04 0.25; at 0.1 0 0.13; orange; both sides
cube Foot; 0.12 0.18 0.03; at 0.1 -0.05 0.015; orange; both sides

## mouse | rat | souris = 0.08
sphere Body; 0.5 0.75 0.45; at 0 0 0.23; grey
sphere Head; 0.34 0.42 0.32; at 0 -0.42 0.3; grey
sphere Nose; 0.06; at 0 -0.64 0.3; pink
sphere Ear; 0.24 0.06 0.24; at 0.16 -0.34 0.5; pink; both sides
sphere Eye; 0.05; at 0.1 -0.57 0.37; black; both sides
cylinder Tail; 0.03 0.03 0.7; at 0 0.65 0.1; pink; turn 85 0 0

## turtle | tortue = 0.3
dome Shell; 1.1 1.3 0.55; at 0 0 0.42; dark green
cylinder Edge; 1.16 1.36 0.1; at 0 0 0.18; light brown; bevel 0.03
sphere Head; 0.32 0.4 0.3; at 0 -0.8 0.32; green
sphere Eye; 0.06; at 0.1 -0.95 0.38; black; both sides
sphere Leg; 0.3 0.36 0.22; at 0.46 0.42 0.11; green; four corners
cone Tail; 0.12 0.12 0.24; at 0 0.72 0.18; green; turn -90 0 0
hexagon Plate; 0.36 0.36 0.05; at 0 0 0.7; green
hexagon Plate; 0.24 0.24 0.04; at 0 0 0.6; green; circle 6 radius 0.33

## frog | grenouille = 0.12
sphere Body; 0.75 0.8 0.55; at 0 0 0.3; green
sphere Belly; 0.6 0.4 0.42; at 0 -0.23 0.25; light green
sphere Eye ball; 0.24; at 0.18 -0.2 0.6; green; both sides
sphere Eye; 0.15; at 0.18 -0.28 0.62; white; both sides
sphere Pupil; 0.08; at 0.18 -0.34 0.63; black; both sides
cube Mouth; 0.42 0.02 0.025; at 0 -0.41 0.34; dark green
sphere Back leg; 0.28 0.5 0.3; at 0.4 0.18 0.17; green; both sides
sphere Foot; 0.22 0.36 0.07; at 0.44 -0.14 0.04; green; both sides
cylinder Front leg; 0.1 0.1 0.26; at 0.24 -0.3 0.13; green; both sides

## butterfly | papillon = 0.08
sphere Body; 0.12 0.8 0.12; at 0 0 0.5; black
sphere Head; 0.16; at 0 -0.42 0.52; black
sphere Wing; 0.8 0.55 0.03; at 0.44 -0.14 0.6; orange; turn 0 -16 0; both sides
sphere Lower wing; 0.55 0.42 0.03; at 0.34 0.26 0.56; yellow; turn 0 -16 0; both sides
sphere Spot; 0.24 0.2 0.05; at 0.56 -0.14 0.635; light blue; turn 0 -16 0; both sides
cylinder Antenna; 0.015 0.015 0.3; at 0.06 -0.55 0.64; black; turn 40 12 0; both sides

## bee | abeille = 0.04
sphere Body; 0.5 0.75 0.5; at 0 0 0.6; yellow
cylinder Stripe; 0.5 0.5 0.09; at 0 0.05 0.6; black; turn 90 0 0
cylinder Stripe; 0.42 0.42 0.08; at 0 0.22 0.6; black; turn 90 0 0
sphere Head; 0.36; at 0 -0.42 0.64; black
sphere Eye; 0.1; at 0.1 -0.55 0.7; white; both sides
sphere Wing; 0.5 0.28 0.04; at 0.28 0.05 0.92; light blue; glass; turn 0 -30 0; both sides
cone Sting; 0.07 0.07 0.16; at 0 0.42 0.58; black; turn -90 0 0

## spider | araignée | araignee = 0.08
sphere Body; 0.7 0.8 0.6; at 0 0.25 0.5; black
sphere Head; 0.45; at 0 -0.3 0.48; black
sphere Eye; 0.09; front of Head, right 0.08, up 0.05; red; glow; both sides
cylinder Leg; 0.05 0.05 0.7; at 0.5 -0.35 0.65; black; turn 0 60 -25; both sides
cylinder Leg; 0.05 0.05 0.7; at 0.55 -0.1 0.65; black; turn 0 60 -8; both sides
cylinder Leg; 0.05 0.05 0.7; at 0.55 0.12 0.65; black; turn 0 60 8; both sides
cylinder Leg; 0.05 0.05 0.7; at 0.5 0.36 0.65; black; turn 0 60 25; both sides
cylinder Foot; 0.04 0.04 0.85; at 0.95 -0.55 0.4; black; turn 0 -18 -25; both sides
cylinder Foot; 0.04 0.04 0.85; at 1 -0.17 0.4; black; turn 0 -18 -8; both sides
cylinder Foot; 0.04 0.04 0.85; at 1 0.19 0.4; black; turn 0 -18 8; both sides
cylinder Foot; 0.04 0.04 0.85; at 0.95 0.56 0.4; black; turn 0 -18 25; both sides

## shark | requin = 1.8
sphere Body; 0.9 3 0.9; at 0 0 0.9; grey
sphere Belly; 0.76 2.6 0.7; at 0 -0.05 0.75; white
pyramid Fin; 0.12 0.8 0.75; at 0 0 1.6; grey
pyramid Tail; 0.12 0.7 1.4; at 0 1.62 1; grey
pyramid Side fin; 0.7 0.5 0.12; at 0.6 -0.2 0.72; grey; turn 0 20 0; both sides
sphere Eye; 0.1; at 0.3 -1.05 1.05; black; both sides
cone Tooth; 0.07 0.07 0.13; at 0.1 -1.32 0.68; white; turn 180 0 0; both sides
cone Tooth; 0.07 0.07 0.13; at 0 -1.36 0.7; white; turn 180 0 0

## whale | baleine = 4
sphere Body; 1.8 4 1.7; at 0 0 0.85; blue
sphere Belly; 1.6 3.5 1.2; at 0 -0.1 0.6; white
sphere Tail stem; 0.6 1.4 0.6; at 0 2.1 1; blue
sphere Tail; 1 0.6 0.15; at 0.45 2.75 1.2; blue; turn 0 0 25; both sides
sphere Side fin; 0.9 0.5 0.12; at 1 -0.3 0.5; blue; turn 0 25 0; both sides
sphere Eye; 0.14; at 0.74 -1.2 0.95; black; both sides
cylinder Water; 0.08 0.08 0.6; at 0 -0.6 2; light blue
sphere Drop; 0.3 0.3 0.2; at 0 -0.6 2.35; light blue; circle 5 radius 0.18

## octopus | pieuvre | poulpe = 0.8
sphere Head; 1.1 1.1 1.2; at 0 0 1.15; purple
sphere Eye; 0.26; front of Head, right 0.22, up 0.02; white; both sides
sphere Pupil; 0.13; at 0.22 -0.6 1.17; black; both sides
cylinder Arm; 0.2 0.2 0.75; at 0 0 0.45; purple; turn 0 -38 0; circle 8 radius 0.5
sphere Arm end; 0.45 0.2 0.18; at 0 0 0.13; purple; circle 8 radius 0.85

## dinosaur | t rex | t-rex | dino | dinosaure = 5
sphere Body; 1 1.7 1.1; at 0 0 1.5; green
sphere Belly; 0.8 1.2 0.8; at 0 -0.18 1.35; light green
cylinder Neck; 0.5 0.5 0.8; at 0 -0.65 2.05; green; turn 30 0 0
cube Head; 0.6 0.95 0.5; at 0 -1.1 2.55; green; bevel 0.12
cube Jaw; 0.5 0.75 0.14; at 0 -1.15 2.2; dark green; bevel 0.04
cone Tooth; 0.07 0.07 0.12; at 0.2 -1.5 2.27; white; turn 180 0 0; both sides
cone Tooth; 0.07 0.07 0.12; at 0.2 -1.3 2.27; white; turn 180 0 0; both sides
sphere Eye; 0.13; at 0.27 -1.05 2.7; yellow; both sides
sphere Leg; 0.45 0.65 0.9; at 0.4 0.1 0.95; green; both sides
cylinder Shin; 0.2 0.2 0.6; at 0.42 0.12 0.35; green; both sides
cube Foot; 0.32 0.55 0.14; at 0.42 -0.02 0.07; dark green; both sides; bevel 0.05
cylinder Arm; 0.1 0.1 0.42; at 0.4 -0.72 1.6; green; turn 50 0 0; both sides
cone Tail; 0.7 0.7 2.2; at 0 1.6 1.35; green; turn -100 0 0
cone Spike; 0.1 0.25 0.28; at 0 0.35 2.1; dark green
cone Spike; 0.1 0.25 0.28; at 0 -0.1 2.12; dark green
cone Spike; 0.1 0.22 0.24; at 0 0.8 1.85; dark green

## dragon = 5
sphere Body; 1 1.8 1; at 0 0 1.2; dark red
sphere Belly; 0.78 1.4 0.75; at 0 -0.12 1.05; orange
cylinder Neck; 0.42 0.42 1.2; at 0 -0.95 1.9; dark red; turn 28 0 0
cube Head; 0.5 0.8 0.42; at 0 -1.45 2.55; dark red; bevel 0.1
cube Snout; 0.36 0.4 0.24; at 0 -1.95 2.45; dark red; bevel 0.07
cone Horn; 0.13 0.13 0.55; at 0.17 -1.2 2.95; beige; turn -35 0 0; both sides
sphere Eye; 0.13; at 0.23 -1.6 2.66; yellow; glow; both sides
cylinder Leg; 0.28 0.28 0.8; at 0.34 0.45 0.45; dark red; four corners
cube Foot; 0.32 0.45 0.14; at 0.34 0.5 0.07; dark red; four corners; bevel 0.04
pyramid Wing; 1.9 1.3 0.08; at 1.2 0.15 2.2; orange; turn 0 -28 -10; both sides
cylinder Wing bone; 0.08 0.08 2; at 1.2 -0.4 2.25; dark red; turn 0 62 -10; both sides
cone Tail; 0.6 0.6 2.2; at 0 1.75 1.05; dark red; turn -96 0 0
pyramid Tail tip; 0.5 0.4 0.08; at 0 2.9 1; orange
cone Spike; 0.09 0.24 0.3; at 0 0.5 1.78; orange
cone Spike; 0.09 0.24 0.3; at 0 0.05 1.82; orange
cone Flame; 0.4 0.4 1; at 0 -2.6 2.35; orange; glow; turn -90 0 0

## garage = 2.7
cube Walls; 3.4 4 2.4; on floor; beige
cube Roof; 3.7 4.3 0.16; on Walls; dark grey
cube Garage door; 2.6 0.1 2; at 0 -2.02 1; white
cube Line; 2.6 0.02 0.03; at 0 -2.08 0.5; grey; times 4 step 0 0 0.4
cube Handle; 0.3 0.05 0.05; at 0 -2.1 0.3; dark grey

## barn | grange | farmhouse | ferme = 6
cube Walls; 5 6 3; on floor; dark red
roof Roof; 6.6 5.8 2; on Walls; dark grey; turn 0 0 90
cube Gate; 2.2 0.1 2.3; at 0 -3.03 1.15; white
cube Gate panel; 1 0.12 2.1; at 0.53 -3.04 1.1; red; both sides
cube Window; 0.8 0.1 0.8; at 0 -3.03 3.6; white
cube Window; 0.08 0.9 0.8; at 2.5 -1 1.8; white; both sides
cube Window; 0.08 0.9 0.8; at 2.5 1.2 1.8; white; both sides

## slide | toboggan = 2.3
cube Slide; 0.7 2.6 0.06; at 0 -0.7 0.85; red; turn 38 0 0
cube Side; 0.06 2.6 0.2; at 0.36 -0.7 0.92; yellow; turn 38 0 0; both sides
cube Platform; 0.8 0.6 0.08; at 0 0.6 1.62; blue
cylinder Post; 0.08 0.08 2.3; at 0.36 0.86 1.15; yellow; both sides
cylinder Post; 0.08 0.08 1.6; at 0.36 0.36 0.8; yellow; both sides
cylinder Rung; 0.05 0.05 0.72; at 0 0.87 0.3; blue; turn 0 90 0; times 4 step 0 0 0.35

## swing | swing set | balançoire | balancoire = 2.3
cylinder Bar; 0.09 0.09 2.8; at 0 0 2.2; red; turn 0 90 0
cylinder Leg; 0.08 0.08 2.35; at 1.35 0.38 1.1; red; turn 18 0 0; four corners
cylinder Rope; 0.02 0.02 1.6; at -0.85 0 1.4; dark brown
cylinder Rope; 0.02 0.02 1.6; at -0.35 0 1.4; dark brown
cylinder Rope; 0.02 0.02 1.6; at 0.35 0 1.4; dark brown
cylinder Rope; 0.02 0.02 1.6; at 0.85 0 1.4; dark brown
cube Seat; 0.6 0.24 0.05; at 0.6 0 0.6; blue; both sides

## fountain | fontaine = 2.6
cylinder Basin; 3 3 0.5; on floor; light grey; bevel 0.05
cylinder Water; 2.7 2.7 0.04; at 0 0 0.5; blue; shiny
cylinder Column; 0.35 0.35 1.3; at 0 0 0.9; light grey
dome Bowl; 1.4 1.4 0.4; at 0 0 1.45; light grey; turn 180 0 0
cylinder Upper water; 1.25 1.25 0.04; at 0 0 1.65; blue; shiny
cone Jet; 0.3 0.3 0.6; at 0 0 1.95; light blue; glass
sphere Drop; 0.12 0.12 0.4; at 0 0 1.2; light blue; circle 10 radius 0.72

## grave | tombstone | gravestone | tombe = 1
cube Stone; 0.8 0.2 0.9; at 0 0 0.45; grey
cylinder Top; 0.8 0.8 0.2; at 0 0 0.9; grey; turn 90 0 0
cube Cross; 0.08 0.03 0.45; at 0 -0.11 0.75; dark grey
cube Cross arm; 0.28 0.03 0.08; at 0 -0.11 0.84; dark grey
cube Earth; 0.9 1.7 0.12; at 0 -0.95 0.05; brown; bevel 0.04

## sign | road sign | signpost | panneau = 2.2
cylinder Pole; 0.08 0.08 2; on floor; grey
cube Sign; 1.1 0.06 0.55; at 0 -0.06 1.75; blue; bevel 0.02
arrow Arrow; 0.4 0.7 0.03; at 0 -0.1 1.75; white; turn 90 90 0

## stop sign | panneau stop = 2.4
cylinder Pole; 0.08 0.08 2; on floor; grey
cylinder Sign; 0.8 0.8 0.05; at 0 -0.06 2; red; turn 90 22.5 0; sides 8
cylinder Rim; 0.86 0.86 0.03; at 0 -0.05 2; white; turn 90 22.5 0; sides 8
text STOP; 0.24; at 0 -0.1 2; white; turn 90 0 0

## traffic cone | road cone | safety cone | cone de chantier | plot = 0.6
cube Base; 0.75 0.75 0.06; on floor; orange; bevel 0.02
cone Cone; 0.5 0.5 0.95; on Base; orange; tip 0.14
cone Stripe; 0.42 0.42 0.2; at 0 0 0.45; white; tip 0.8

## fire hydrant | hydrant | borne a incendie | borne à incendie = 0.9
cylinder Base; 0.55 0.55 0.1; on floor; red
cylinder Body; 0.4 0.4 0.75; on Base; red
dome Cap; 0.46 0.46 0.24; at 0 0 0.95; red
cylinder Nut; 0.1 0.1 0.12; at 0 0 1.1; yellow
cylinder Outlet; 0.18 0.18 0.16; right of Body, up 0.12; yellow; both sides
cylinder Front outlet; 0.24 0.24 0.16; front of Body, up 0.06; yellow

## bus | school bus | autobus | car scolaire = 3
cube Body; 2.3 7.5 2.2; at 0 0 1.6; yellow; bevel 0.15
cube Window; 2.34 0.75 0.7; at 0 -2.2 2.05; black; times 6 step 0 0.95 0
cube Windshield; 1.9 0.1 0.9; at 0 -3.73 2; black
cube Stripe; 2.34 7 0.12; at 0 0 1.4; black
cylinder Wheel; 0.95 0.95 0.35; at 1 2.3 0.48; black; turn 0 90 0; four corners
sphere Headlight; 0.3 0.14 0.24; at 0.8 -3.74 0.95; white; glow; both sides
cube Tail light; 0.3 0.06 0.2; at 0.85 3.75 0.95; red; both sides

## motorcycle | motorbike | moto | scooter = 1.1
torus Wheel; 0.66 0.66 0.15; at 0 -0.72 0.33; black; turn 0 90 0; thin 0.11
torus Wheel; 0.66 0.66 0.17; at 0 0.72 0.33; black; turn 0 90 0; thin 0.12
cylinder Rim; 0.4 0.4 0.08; at 0 -0.72 0.33; light grey; metal; turn 0 90 0
cylinder Rim; 0.4 0.4 0.08; at 0 0.72 0.33; light grey; metal; turn 0 90 0
cube Engine; 0.3 0.5 0.38; at 0 0 0.45; dark grey; metal; bevel 0.05
sphere Tank; 0.36 0.65 0.32; at 0 -0.15 0.82; red; shiny
cube Seat; 0.3 0.65 0.12; at 0 0.42 0.8; black; bevel 0.05
cylinder Fork; 0.07 0.07 0.75; at 0.1 -0.58 0.66; light grey; metal; turn -22 0 0; both sides
cylinder Handlebar; 0.04 0.04 0.75; at 0 -0.42 1.06; black; turn 0 90 0
sphere Headlight; 0.24 0.2 0.24; at 0 -0.62 0.92; yellow; glow
cylinder Exhaust; 0.1 0.1 0.8; at 0.2 0.45 0.35; light grey; metal; turn 85 0 0

## helicopter | hélicoptère | helicoptere = 3.2
sphere Body; 1.3 2.2 1.3; at 0 0 1.2; blue; shiny
sphere Cockpit; 1.1 1 0.95; at 0 -0.66 1.32; black; shiny
cylinder Tail; 0.3 0.3 2.6; at 0 2 1.4; blue; turn 90 0 0
pyramid Tail fin; 0.08 0.5 0.7; at 0 3.2 1.75; red
cube Tail rotor; 0.04 0.1 0.9; at 0.14 3.2 1.5; dark grey
cylinder Mast; 0.12 0.12 0.4; at 0 0 2; dark grey
cube Rotor; 5 0.2 0.04; at 0 0 2.2; dark grey
cube Rotor; 0.2 5 0.04; at 0 0 2.2; dark grey
cylinder Skid; 0.09 0.09 2.2; at 0.55 0 0.3; dark grey; turn 90 0 0; both sides
cylinder Strut; 0.06 0.06 0.5; at 0.48 0.5 0.5; dark grey; four corners

## tank | char = 2.4
cube Body; 2 3.6 0.6; at 0 0 0.85; dark green; bevel 0.08
cube Track; 0.5 3.9 0.75; at 1.05 0 0.42; black; bevel 0.2; both sides
cylinder Wheel; 0.5 0.5 0.54; at 1.05 -1.35 0.35; dark grey; turn 0 90 0; times 4 step 0 0.9 0; both sides
cylinder Turret; 1.5 1.5 0.55; at 0 0.2 1.42; dark green; bevel 0.08
cylinder Barrel; 0.2 0.2 2.4; at 0 -1.6 1.45; dark green; turn 90 0 0
cylinder Muzzle; 0.28 0.28 0.3; at 0 -2.8 1.45; black; turn 90 0 0
cylinder Hatch; 0.5 0.5 0.1; at 0.3 0.4 1.74; dark grey

## tractor | tracteur = 2.8
cube Hood; 0.85 1.7 0.7; at 0 -0.75 1.1; green; bevel 0.08
cube Cab; 1.1 1.1 1.2; at 0 0.65 1.75; black; shiny; bevel 0.06
cube Roof; 1.25 1.25 0.1; on Cab; green
cube Frame; 0.9 2.6 0.3; at 0 -0.15 0.7; dark grey
cylinder Back wheel; 1.5 1.5 0.42; at 0.78 0.75 0.75; black; turn 0 90 0; both sides
cylinder Back rim; 0.8 0.8 0.44; at 0.79 0.75 0.75; yellow; turn 0 90 0; both sides
cylinder Front wheel; 0.8 0.8 0.28; at 0.62 -1.2 0.4; black; turn 0 90 0; both sides
cylinder Front rim; 0.42 0.42 0.3; at 0.63 -1.2 0.4; yellow; turn 0 90 0; both sides
cylinder Exhaust; 0.1 0.1 0.8; at 0.25 -0.9 1.8; dark grey
sphere Headlight; 0.18; at 0.28 -1.6 1.2; yellow; glow; both sides

## submarine | sous marin | sous-marin = 5
sphere Body; 1.4 4 1.4; at 0 0 0.9; yellow
cube Tower; 0.6 0.9 0.7; at 0 -0.1 1.75; yellow; bevel 0.12
cylinder Periscope; 0.1 0.1 0.6; at 0 -0.2 2.3; dark grey
cylinder Periscope end; 0.1 0.1 0.25; at 0 -0.3 2.55; dark grey; turn 90 0 0
cylinder Window rim; 0.42 0.42 0.12; at 0.62 -0.7 1; dark grey; turn 0 90 0; both sides
sphere Window; 0.2 0.32 0.32; at 0.64 -0.7 1; light blue; shiny; both sides
cylinder Window rim; 0.42 0.42 0.12; at 0.66 0.1 1; dark grey; turn 0 90 0; both sides
sphere Window; 0.2 0.32 0.32; at 0.68 0.1 1; light blue; shiny; both sides
cube Propeller; 0.9 0.06 0.2; at 0 2.05 0.9; dark grey
cube Propeller; 0.2 0.06 0.9; at 0 2.05 0.9; dark grey

## fridge | refrigerator | frigo | réfrigérateur = 1.8
cube Fridge; 0.75 0.7 1.8; on floor; light grey; bevel 0.03
cube Gap; 0.76 0.71 0.02; at 0 0 1.15; dark grey
cube Handle; 0.04 0.05 0.35; at -0.28 -0.37 1.4; dark grey
cube Handle; 0.04 0.05 0.5; at -0.28 -0.37 0.8; dark grey

## stove | oven | cooker | four | cuisinière = 0.93
cube Stove; 0.7 0.65 0.9; on floor; white; bevel 0.02
cube Top; 0.7 0.65 0.03; on Stove; black
cylinder Plate; 0.22 0.22 0.02; at 0.16 0.14 0.94; dark red; four corners
cube Window; 0.5 0.03 0.32; at 0 -0.33 0.45; black; shiny
cylinder Knob; 0.06 0.06 0.05; at -0.24 -0.34 0.8; dark grey; turn 90 0 0; times 5 step 0.12 0 0
cube Handle; 0.5 0.05 0.03; at 0 -0.36 0.67; dark grey

## toilet | toilettes | wc = 0.8
cylinder Foot; 0.3 0.42 0.35; on floor; white
sphere Bowl; 0.46 0.62 0.36; at 0 -0.06 0.38; white; shiny
torus Seat; 0.44 0.56 0.05; at 0 -0.08 0.5; white; thin 0.12
cube Tank; 0.46 0.2 0.42; at 0 0.32 0.66; white; shiny; bevel 0.03
cylinder Button; 0.07 0.07 0.03; on Tank; light grey; metal

## bathtub | bath | baignoire = 0.75
cube Tub; 1.7 0.8 0.55; on floor; white; shiny; bevel 0.12
cube Water; 1.45 0.58 0.04; at 0 0 0.55; light blue; shiny; bevel 0.01
cylinder Tap; 0.05 0.05 0.25; at -0.72 0 0.66; light grey; metal
cylinder Spout; 0.04 0.04 0.16; at -0.65 0 0.77; light grey; metal; turn 0 90 0

## washing machine | machine a laver | machine à laver | lave linge = 0.86
cube Machine; 0.62 0.6 0.86; on floor; white; bevel 0.02
torus Door; 0.42 0.42 0.05; at 0 -0.31 0.42; light grey; metal; turn 90 0 0; thin 0.1
cylinder Glass; 0.36 0.36 0.03; at 0 -0.31 0.42; dark blue; shiny; turn 90 0 0
cube Panel; 0.56 0.02 0.1; at 0 -0.3 0.77; light grey
cylinder Knob; 0.07 0.07 0.04; at 0.2 -0.32 0.77; dark grey; turn 90 0 0

## wardrobe | closet | armoire | cupboard | placard = 2
cube Wardrobe; 1.3 0.6 2; on floor; brown; bevel 0.02
cube Door; 0.6 0.03 1.8; at 0.32 -0.31 1; light brown; both sides
cylinder Handle; 0.03 0.03 0.2; at 0.06 -0.34 1; gold; both sides

## nightstand | bedside table | table de nuit | table de chevet = 0.55
cube Body; 0.45 0.4 0.5; at 0 0 0.3; brown; bevel 0.02
cube Drawer; 0.38 0.03 0.17; at 0 -0.2 0.42; light brown
cube Drawer; 0.38 0.03 0.17; at 0 -0.2 0.2; light brown
sphere Knob; 0.04; at 0 -0.23 0.42; gold
sphere Knob; 0.04; at 0 -0.23 0.2; gold

## rug | carpet | tapis = 0.02
cube Rug; 2.6 1.8 0.02; on floor; dark red
cube Middle; 2.2 1.4 0.022; on floor; beige
cube Centre; 1.7 0.95 0.024; on floor; dark red

## picture | painting | frame | picture frame | tableau | cadre = 0.6
cube Frame; 1.1 0.06 0.8; at 0 0 0.4; brown; bevel 0.01
cube Sky; 0.94 0.02 0.64; at 0 -0.03 0.4; light blue
cube Grass; 0.94 0.022 0.22; at 0 -0.032 0.19; green
sphere Sun; 0.16 0.02 0.16; at 0.26 -0.04 0.57; yellow
pyramid Mountain; 0.5 0.02 0.3; at -0.18 -0.036 0.44; grey

## mirror | miroir = 1.7
cube Frame; 0.8 0.05 1.7; at 0 0 0.85; gold; bevel 0.02
cube Glass; 0.68 0.02 1.58; at 0 -0.025 0.85; white; metal; shiny

## window | fenetre | fenêtre = 1.2
cube Frame; 1.2 0.1 1.3; at 0 0 0.65; white
cube Glass; 0.48 0.12 0.52; at 0.27 0 0.35; light blue; shiny; both sides
cube Glass; 0.48 0.12 0.52; at 0.27 0 0.94; light blue; shiny; both sides
cube Sill; 1.36 0.24 0.05; at 0 -0.05 0; white

## wall | mur = 2.5
cube Wall; 4 0.2 2.5; on floor; white

## guitar | guitare = 1
cylinder Body; 0.62 0.62 0.13; at 0 0 0.32; orange; turn 90 0 0; bevel 0.02
cylinder Upper body; 0.46 0.46 0.13; at 0 0 0.68; orange; turn 90 0 0; bevel 0.02
cylinder Hole; 0.18 0.18 0.14; at 0 -0.002 0.56; black; turn 90 0 0
cube Neck; 0.08 0.05 0.75; at 0 -0.05 1.15; dark brown
cube Head; 0.13 0.05 0.2; at 0 -0.05 1.6; dark brown; bevel 0.01
cube Bridge; 0.18 0.03 0.04; at 0 -0.075 0.25; dark brown
cylinder String; 0.005 0.005 1.32; at -0.025 -0.085 0.92; light grey; times 4 step 0.0167 0 0
cylinder Peg; 0.03 0.03 0.05; at 0.08 -0.05 1.55; light grey; metal; turn 0 90 0; both sides
cylinder Peg; 0.03 0.03 0.05; at 0.08 -0.05 1.64; light grey; metal; turn 0 90 0; both sides

## piano = 1.2
cube Body; 1.5 0.6 1.2; on floor; black; shiny; bevel 0.02
cube Shelf; 1.5 0.35 0.12; at 0 -0.42 0.68; black; shiny
cube Keys; 1.36 0.22 0.04; at 0 -0.46 0.75; white
cube Black key; 0.03 0.13 0.03; at -0.6 -0.41 0.78; black; times 16 step 0.08 0 0
cube Leg; 0.08 0.08 0.62; at 0.68 -0.52 0.31; black; both sides
cube Stand; 0.6 0.03 0.25; at 0 -0.31 0.98; dark brown

## drum | tambour = 0.5
cylinder Drum; 1 1 0.6; on floor; red; shiny
cylinder Skin; 0.98 0.98 0.03; on Drum; white
torus Rim; 1.06 1.06 0.06; at 0 0 0.6; gold; thin 0.04
torus Rim; 1.06 1.06 0.06; at 0 0 0.03; gold; thin 0.04
cylinder Stick; 0.04 0.04 0.8; at 0.1 0 0.66; light brown; turn 88 0 35
cylinder Stick; 0.04 0.04 0.8; at -0.1 0 0.68; light brown; turn 88 0 -35

## game controller | controller | gamepad | manette = 0.08
cube Body; 1.2 0.55 0.22; at 0 0 0.3; white; bevel 0.09
sphere Grip; 0.42 0.7 0.3; at 0.48 -0.26 0.24; white; both sides
cylinder Stick; 0.18 0.18 0.14; at 0.22 -0.12 0.44; black; both sides
sphere Red button; 0.1 0.1 0.06; at 0.5 0.08 0.42; red
sphere Blue button; 0.1 0.1 0.06; at 0.32 0.08 0.42; blue
sphere Yellow button; 0.1 0.1 0.06; at 0.41 0.17 0.42; yellow
sphere Green button; 0.1 0.1 0.06; at 0.41 -0.01 0.42; green
cube Pad; 0.24 0.08 0.05; at -0.41 0.08 0.42; black
cube Pad; 0.08 0.24 0.05; at -0.41 0.08 0.42; black

## headphones | headset | casque audio | écouteurs = 0.18
torus Band; 0.9 0.9 0.1; at 0 0 0.45; black; turn 90 0 0; thin 0.05
cube Cut off; 2 1 0.5; at 0 0 0.15; white
cut Band; with Cut off
cylinder Cup; 0.42 0.42 0.16; at 0.42 0 0.36; dark grey; turn 0 90 0; both sides; bevel 0.03
torus Cushion; 0.42 0.42 0.14; at 0.33 0 0.36; black; turn 0 90 0; both sides; thin 0.14

## speaker | loudspeaker | enceinte | haut parleur = 0.6
cube Box; 0.7 0.6 1.2; on floor; black; bevel 0.02
torus Rim; 0.56 0.56 0.06; at 0 -0.3 0.42; dark grey; turn 90 0 0; thin 0.08
dome Cone; 0.46 0.46 0.08; at 0 -0.32 0.42; grey; turn 90 0 0
torus Small rim; 0.32 0.32 0.05; at 0 -0.3 0.92; dark grey; turn 90 0 0; thin 0.09
dome Small cone; 0.25 0.25 0.06; at 0 -0.32 0.92; grey; turn 90 0 0

## bowl | bol = 0.09
dome Bowl; 1 1 0.5; at 0 0 0.25; white; shiny; turn 180 0 0
cylinder Soup; 0.9 0.9 0.02; at 0 0 0.5; orange
cylinder Foot; 0.4 0.4 0.06; on floor; white

## teapot | théière | theiere | kettle | bouilloire = 0.2
sphere Pot; 1 1 0.8; at 0 0 0.4; white; shiny
sphere Lid; 0.55 0.55 0.2; at 0 0 0.76; white; shiny
sphere Knob; 0.13; at 0 0 0.9; gold
cylinder Spout; 0.14 0.14 0.5; at -0.6 0 0.5; white; shiny; turn 0 -45 0
torus Handle; 0.5 0.5 0.1; at 0.52 0 0.42; white; shiny; turn 90 0 0; thin 0.09

## pan | frying pan | poêle | poele = 0.07
cylinder Pan; 1 1 0.16; on floor; black; bevel 0.03
cylinder Inside; 0.88 0.88 0.02; at 0 0 0.16; dark grey
cube Handle; 0.1 0.9 0.05; at 0 -0.9 0.12; black; bevel 0.02
sphere Egg white; 0.5 0.45 0.05; at 0.05 0.05 0.18; white
sphere Yolk; 0.18 0.18 0.1; at 0.05 0.05 0.2; yellow

## knife | couteau = 0.25
cube Blade; 0.12 0.015 0.8; at 0 0 0.85; light grey; metal
cube Handle; 0.1 0.05 0.4; at 0 0 0.22; black; bevel 0.02

## backpack | bag | sac a dos | sac à dos | school bag = 0.45
cube Bag; 0.7 0.35 0.9; on floor; blue; bevel 0.1
cube Pocket; 0.52 0.14 0.42; at 0 -0.22 0.3; dark blue; bevel 0.05
torus Handle; 0.24 0.24 0.05; at 0 0.05 0.92; black; turn 90 0 0; thin 0.08
cube Strap; 0.1 0.06 0.75; at 0.2 0.2 0.45; dark blue; bevel 0.02; both sides
cube Zip; 0.44 0.02 0.03; at 0 -0.295 0.42; gold

## suitcase | valise | luggage = 0.75
cube Case; 0.8 0.35 1.1; at 0 0 0.62; orange; bevel 0.06
cube Line; 0.82 0.37 0.02; at 0 0 0.35; dark red; times 4 step 0 0 0.18
cylinder Bar; 0.03 0.03 0.35; at 0.15 0.08 1.32; light grey; metal; both sides
cube Handle; 0.36 0.05 0.05; at 0 0.08 1.5; black; bevel 0.01
cylinder Wheel; 0.1 0.1 0.06; at 0.3 0.1 0.05; black; turn 0 90 0; four corners

## ladder | échelle | echelle = 2.5
cube Side; 0.07 0.05 2.6; at 0.26 0 1.3; light brown; both sides
cylinder Rung; 0.05 0.05 0.5; at 0 0 0.25; light brown; turn 0 90 0; times 8 step 0 0 0.3

## bucket | seau = 0.3
cone Bucket; 0.8 0.8 0.7; at 0 0 0.35; blue; turn 180 0 0; tip 0.75
cylinder Water; 0.72 0.72 0.02; at 0 0 0.69; light blue; shiny
torus Handle; 0.82 0.82 0.04; at 0 0 0.68; light grey; metal; turn 65 0 0; thin 0.02

## light bulb | bulb | ampoule = 0.11
sphere Bulb; 0.8 0.8 0.85; at 0 0 0.95; yellow; glow
cone Neck; 0.6 0.6 0.35; at 0 0 0.55; yellow; glow; turn 180 0 0; tip 0.55
cylinder Thread; 0.36 0.36 0.3; at 0 0 0.24; light grey; metal
sphere Contact; 0.16; at 0 0 0.08; dark grey

## bell | cloche = 0.2
dome Bell; 1 1 0.8; at 0 0 0.65; gold
torus Edge; 1.12 1.12 0.12; at 0 0 0.27; gold; thin 0.06
sphere Clapper; 0.2; at 0 0 0.18; dark brown
torus Ring; 0.22 0.22 0.05; at 0 0 1.1; gold; turn 90 0 0; thin 0.12

## flag | drapeau | french flag = 3
cylinder Pole; 0.08 0.08 3; on floor; light grey; metal
sphere Tip; 0.16; at 0 0 3.02; gold
cube Blue; 0.5 0.03 1; at 0.29 0 2.45; blue
cube White; 0.5 0.03 1; at 0.79 0 2.45; white
cube Red; 0.5 0.03 1; at 1.29 0 2.45; red

## anchor | ancre = 1.2
cylinder Shaft; 0.14 0.14 1.4; at 0 0 0.85; dark grey; metal
torus Ring; 0.34 0.34 0.07; at 0 0 1.68; dark grey; metal; turn 90 0 0; thin 0.1
cylinder Bar; 0.1 0.1 0.8; at 0 0 1.35; dark grey; metal; turn 0 90 0
torus Arms; 1.3 1.3 0.12; at 0 0 0.75; dark grey; metal; turn 90 0 0; thin 0.055
cube Cut off; 2 1 1; at 0 0 1.1; white
cut Arms; with Cut off
cone Tip; 0.26 0.14 0.3; at 0.59 0 0.66; dark grey; metal; both sides

## magnet | aimant = 0.12
torus Bend; 1.1 1.1 0.24; at 0 0 0.55; red; turn 90 0 0; thin 0.13
cube Cut off; 2 1 1; at 0 0 1.05; white
cut Bend; with Cut off
cylinder Arm; 0.27 0.27 0.45; at 0.41 0 0.76; red; both sides
cylinder Tip; 0.28 0.28 0.22; at 0.41 0 1.08; light grey; metal; both sides

## skull | crane | crâne = 0.22
sphere Skull; 0.9 1 0.85; at 0 0 0.85; white
cube Jaw; 0.5 0.5 0.35; at 0 -0.2 0.35; white; bevel 0.08
sphere Eye; 0.25 0.12 0.26; at 0.18 -0.45 0.8; black; both sides
pyramid Nose; 0.14 0.12 0.18; at 0 -0.48 0.6; black
cube Gap; 0.02 0.03 0.2; at -0.15 -0.46 0.32; black; times 5 step 0.075 0 0

## bone | os = 0.06
cylinder Bone; 0.2 0.2 1; at 0 0 0.16; white; turn 0 90 0
sphere End; 0.3; at 0.52 0.12 0.16; white; four corners

## egg | oeuf | œuf | easter egg = 0.06
sphere Egg; 0.8 0.8 1.05; at 0 0 0.52; beige

## banana | banane = 0.1
torus Banana; 1.6 1.6 0.3; at 0 0 0.8; yellow; turn 90 0 0; thin 0.1
cube Cut off; 3 1 1.4; at 0 0 1.25; white
cut Banana; with Cut off
sphere Tip; 0.14; at 0.7 0 0.55; dark brown; both sides

## orange | clementine | mandarine = 0.08
sphere Orange; 1 1 0.95; at 0 0 0.47; orange
cylinder Stem; 0.08 0.08 0.04; at 0 0 0.94; dark green
sphere Leaf; 0.4 0.2 0.04; at 0.2 0 0.97; green; turn 0 -12 0

## lemon | citron = 0.06
sphere Lemon; 0.75 1 0.75; at 0 0 0.37; yellow
sphere Tip; 0.2 0.25 0.2; at 0 -0.5 0.37; yellow
sphere Tip; 0.2 0.25 0.2; at 0 0.5 0.37; yellow
sphere Leaf; 0.3 0.4 0.04; at 0.1 0.6 0.5; green; turn 0 0 20

## strawberry | fraise = 0.04
cone Berry; 0.9 0.9 1; at 0 0 0.52; red; turn 180 0 0; bevel 0.2
sphere Top; 0.86 0.86 0.4; at 0 0 0.95; red
sphere Seed; 0.05 0.03 0.08; at 0 0 0.8; yellow; circle 9 radius 0.4
sphere Seed; 0.05 0.03 0.08; at 0 0 0.55; yellow; circle 7 radius 0.29
sphere Leaf; 0.42 0.18 0.05; at 0 0 1.14; green; turn 0 14 0; circle 6 radius 0.2
cylinder Stem; 0.06 0.06 0.2; at 0 0 1.24; dark green

## watermelon | pasteque | pastèque = 0.25
sphere Melon; 1.6 1.2 1.2; at 0 0 0.6; dark green
sphere Stripe; 1.62 0.34 1.23; at 0 0 0.6; light green
sphere Stripe; 1.62 0.34 1.23; at 0 0 0.6; light green; turn 45 0 0
sphere Stripe; 1.62 0.34 1.23; at 0 0 0.6; light green; turn 90 0 0
sphere Stripe; 1.62 0.34 1.23; at 0 0 0.6; light green; turn 135 0 0

## cherry | cherries | cerise | cerises = 0.05
sphere Cherry; 0.6; at 0.36 0 0.3; red; shiny; both sides
cylinder Stem; 0.04 0.04 0.9; at 0.18 0 0.95; dark green; turn 0 -22 0; both sides
sphere Leaf; 0.5 0.24 0.04; at 0.2 0 1.4; green; turn 0 -15 0

## pumpkin | citrouille | halloween pumpkin | jack o lantern = 0.35
sphere Pumpkin; 0.7 1.2 0.95; at 0 0 0.48; orange
sphere Rib; 1.2 0.7 0.95; at 0 0 0.48; orange
sphere Rib; 1.2 0.7 0.95; at 0 0 0.48; orange; turn 0 0 45
sphere Rib; 1.2 0.7 0.95; at 0 0 0.48; orange; turn 0 0 -45
cylinder Stem; 0.13 0.13 0.25; at 0 0 1; dark green; turn 0 14 0
pyramid Eye; 0.22 0.12 0.2; at 0.21 -0.52 0.62; black; both sides
cube Mouth; 0.34 0.1 0.07; at 0 -0.56 0.34; black
cube Tooth; 0.07 0.1 0.09; at 0.15 -0.54 0.37; black; both sides

## bread | baguette | pain = 0.08
sphere Bread; 0.55 1.8 0.42; at 0 0 0.2; light brown
cube Cut; 0.36 0.06 0.05; at 0 -0.5 0.39; beige; turn 0 0 25; times 5 step 0 0.25 0; bevel 0.02

## cheese | fromage = 0.08
roof Cheese; 1.2 1.1 0.55; at 0 0 0.3; yellow; turn 90 0 0
sphere Hole; 0.2; at 0.1 -0.02 0.57; orange
sphere Hole; 0.15; at -0.22 0.16 0.57; orange
sphere Hole; 0.13; at 0.3 0.3 0.57; orange

## hot dog | hotdog = 0.07
sphere Bun; 0.62 1.7 0.42; at 0.17 0 0.22; light brown; both sides
sphere Sausage; 0.34 1.9 0.34; at 0 0 0.42; dark red; shiny
cylinder Mustard; 0.06 0.06 0.24; at 0 -0.6 0.6; yellow; turn 90 0 40; times 7 step 0 0.2 0

## fries | french fries | frites = 0.14
cone Box; 0.8 0.5 0.8; at 0 0 0.4; red; turn 180 0 0; tip 0.75; sides 24
cube Fry; 0.09 0.09 0.8; at -0.24 -0.08 0.95; yellow; turn 6 -8 0; times 5 step 0.12 0 0
cube Fry; 0.09 0.09 0.8; at -0.2 0.07 1.05; yellow; turn -6 8 0; times 5 step 0.1 0 0

## cookie | biscuit = 0.02
cylinder Cookie; 1.2 1.2 0.18; on floor; light brown; bevel 0.06
sphere Chocolate; 0.16 0.16 0.1; at 0 0 0.18; dark brown; circle 6 radius 0.38
sphere Chocolate; 0.16 0.16 0.1; at 0 0 0.18; dark brown; circle 3 radius 0.15

## lollipop | candy | sucette | bonbon = 0.18
cylinder Candy; 0.9 0.9 0.2; at 0 0 1.5; pink; turn 90 0 0; bevel 0.06; shiny
torus Swirl; 0.62 0.62 0.24; at 0 0 1.5; white; turn 90 0 0; thin 0.05
torus Swirl; 0.3 0.3 0.24; at 0 0 1.5; white; turn 90 0 0; thin 0.06
cylinder Stick; 0.07 0.07 1.1; on floor; white

## can | soda can | canette | soda = 0.12
cylinder Can; 0.62 0.62 1.15; on floor; red; metal; bevel 0.04
cylinder Lid; 0.54 0.54 0.02; at 0 0 1.16; light grey; metal
cube Stripe; 0.2 0.63 0.8; at 0 0 0.57; white
sphere Opening; 0.18 0.12 0.02; at 0 -0.12 1.17; black

## bomb | bombe = 0.4
sphere Bomb; 1.2; at 0 0 0.6; black; shiny
cylinder Cap; 0.34 0.34 0.2; at 0 0 1.22; dark grey
cylinder Fuse; 0.06 0.06 0.4; at 0.06 0 1.45; beige; turn 0 18 0
sphere Spark; 0.18; at 0.13 0 1.68; orange; glow

## bow | bow and arrow | arc = 1.2
torus Bow; 1.8 1.8 0.07; at 0 0 0.9; brown; turn 90 0 0; thin 0.02
cube Cut off; 1.4 1 3; at 0.4 0 0.9; white
cut Bow; with Cut off
cylinder String; 0.012 0.012 1.7; at -0.3 0 0.9; white
cylinder Shaft; 0.03 0.03 1.1; at -0.45 0 0.9; light brown; turn 0 90 0
cone Tip; 0.09 0.09 0.16; at -1.05 0 0.9; light grey; metal; turn 0 -90 0

## magic staff | staff | wand | baton magique | bâton magique | magic wand = 1.7
cylinder Staff; 0.09 0.09 1.8; on floor; dark brown
torus Ring; 0.42 0.42 0.07; at 0 0 1.95; gold; turn 90 0 0; thin 0.08
icosphere Crystal; 0.26 0.26 0.3; at 0 0 1.95; light blue; glow

## helmet | casque = 0.35
sphere Helmet; 1 1.1 1; at 0 0 0.55; light grey; metal
cube Cut off; 2 2 0.6; at 0 0 -0.1; white
cut Helmet; with Cut off
torus Rim; 1.04 1.14 0.1; at 0 0 0.3; gold; metal; thin 0.05
cube Eye; 0.22 0.3 0.1; at 0.16 -0.44 0.56; black; both sides; bevel 0.03
cube Nose guard; 0.08 0.14 0.4; at 0 -0.52 0.42; gold; metal; bevel 0.02
cone Horn; 0.2 0.2 0.6; at 0.56 0 0.85; beige; turn 0 45 0; both sides

## portal | portail | magic portal = 2.8
torus Rim; 2.4 2.4 0.35; at 0 0 1.4; dark grey; turn 90 0 0; thin 0.08
cylinder Light; 2.1 2.1 0.05; at 0 0 1.4; purple; glow; turn 90 0 0
torus Swirl; 1.5 1.5 0.08; at 0 -0.03 1.4; light blue; glow; turn 90 0 0; thin 0.03
torus Swirl; 0.8 0.8 0.08; at 0 -0.03 1.4; pink; glow; turn 90 0 0; thin 0.05
cube Step; 2.2 1 0.2; on floor; grey; bevel 0.03

## spring | ressort = 0.1
torus Coil; 1 1 0.12; at 0 0 0.12; light grey; metal; turn 6 0 0; thin 0.06; times 7 step 0 0 0.17

## satellite = 4
cube Body; 0.9 0.9 1.1; at 0 0 1.5; gold; metal; bevel 0.03
cube Panel; 2 0.04 0.8; at 1.7 0 1.5; dark blue; shiny; both sides
cube Line; 0.03 0.06 0.8; at 1.03 0 1.5; light grey; times 4 step 0.45 0 0; both sides
cylinder Arm; 0.07 0.07 0.4; right of Body; light grey; both sides
dome Dish; 0.9 0.9 0.3; at 0 -0.66 1.6; white; turn -90 0 0
cylinder Antenna; 0.04 0.04 0.5; on Body; light grey

## earth | globe | terre | world | planet earth = 3
sphere Earth; 2; at 0 0 1.4; blue; shiny
icosphere Land; 1.1 0.9 1.1; at 0.3 -0.52 1.75; green; rough 0.16
icosphere Land; 0.8 0.7 1; at -0.45 -0.55 0.95; green; rough 0.14
icosphere Land; 1 1 0.9; at 0.2 0.55 1.4; green; rough 0.16
dome Ice; 0.75 0.75 0.14; at 0 0 2.36; white

## camera model | photo camera | appareil photo = 0.1
cube Body; 1.3 0.5 0.8; on floor; black; bevel 0.05
cylinder Lens; 0.62 0.62 0.45; front of Body; dark grey; bevel 0.03
cylinder Glass; 0.46 0.46 0.04; at 0 -0.72 0.4; dark blue; shiny; turn 90 0 0
cube Finder; 0.4 0.36 0.2; on Body; black; bevel 0.03
cylinder Button; 0.14 0.14 0.07; at 0.46 0 0.83; red
cube Flash; 0.24 0.04 0.15; at -0.44 -0.25 0.64; white; glow

## village | small village | town | hamlet | petit village
thing grass; 34
thing house; 5; at -8 4 0; turn 0 0 25
thing house; 5; at 8 4 0; blue; turn 0 0 -25
thing house; 5; at -9 -6 0; light green; turn 0 0 60
thing house; 5.4; at 9 -6 0; yellow; turn 0 0 -60
thing church; 8; at 0 9 0
thing well; 2.4; at 0 -1 0
thing tree; 4; at -3.5 6.5 0
thing tree; 4.4; at 4 5.5 0
thing pine tree; 4.6; at -13 0 0
thing pine tree; 4.2; at 13 -1 0
thing tree; 3.8; at -3.5 -9 0
thing bench; 0.9; at 3 -2 0; turn 0 0 -60
thing street lamp; 3; at -2.6 -3 0
thing person; 1.8; at 1.6 -4 0

## forest scene | wood scene | clearing | clairiere | clairière
thing grass; 30
thing pine tree; 4.5; at -8 6 0
thing pine tree; 5; at -4 9 0
thing pine tree; 4.2; at 1 10 0
thing pine tree; 5.2; at 6 8 0
thing pine tree; 4.4; at 10 3 0
thing tree; 4; at -10 1 0
thing tree; 4.4; at -9 -5 0
thing tree; 4.2; at 9 -4 0
thing campfire; 1; at 0 0 0
thing tent; 1.9; at -3.5 2.5 0; turn 0 0 40
thing tent; 1.9; at 3.6 2.4 0; blue; turn 0 0 -40
thing rock; 1; at 3 -3 0
thing mushroom; 0.5; at -5 -2 0
thing bush; 0.9; at 6 -7 0
thing bush; 0.9; at -4 -7 0

## city | street | ville | rue | downtown
cube Road; 6 44 0.04; at 0 0 0.02; dark grey
cube Line; 0.18 1.6 0.05; at 0 -18 0.025; white; times 10 step 0 4 0
cube Sidewalk; 2 44 0.16; at 4 0 0.08; light grey; both sides
thing skyscraper; 14; at 8.5 -14 0
thing skyscraper; 20; at 8.5 -4 0; dark blue
thing skyscraper; 12; at 8.5 6 0; light brown
thing skyscraper; 17; at 8.5 16 0
thing skyscraper; 18; at -8.5 -14 0; light brown
thing skyscraper; 13; at -8.5 -4 0
thing skyscraper; 22; at -8.5 6 0
thing skyscraper; 15; at -8.5 16 0; dark blue
thing car; 1.5; at 1.6 -8 0
thing car; 1.5; at -1.6 2 0; blue; turn 0 0 180
thing bus; 2.8; at 1.6 9 0
thing traffic light; 3.6; at 3.6 -1 0
thing street lamp; 4; at -3.8 -10 0
thing street lamp; 4; at -3.8 8 0
thing person; 1.8; at 4.2 -11 0
thing tree; 4; at -4.2 -1 0

## farm | farm scene
thing grass; 34
thing barn; 5.5; at -7 6 0; turn 0 0 20
thing windmill; 7; at 9 8 0
thing tractor; 2.5; at 2 2 0; turn 0 0 -50
thing cow; 1.7; at 5 -5 0; turn 0 0 60
thing cow; 1.7; at 9 -4 0; turn 0 0 -30
thing horse; 2.2; at -9 -5 0; turn 0 0 40
thing pig; 0.9; at -3 -4 0; turn 0 0 20
thing pig; 0.9; at -4.6 -5 0; turn 0 0 -50
thing sheep; 1.1; at 1 -7 0
thing chicken; 0.5; at -1 -1 0
thing chicken; 0.5; at 0 -2 0; turn 0 0 90
thing fence; 1.1; at -8 -9 0
thing fence; 1.1; at -4.2 -9 0
thing fence; 1.1; at 3.4 -9 0
thing fence; 1.1; at 7.2 -9 0
thing tree; 4.4; at -14 0 0

## playground | aire de jeux | park | parc
thing grass; 22
thing slide; 2.2; at -4 2 0
thing swing; 2.3; at 3.5 3 0
cube Sandbox; 3 3 0.3; at -4 -4 0.15; brown
cube Sand; 2.7 2.7 0.32; at -4 -4 0.16; beige
thing bucket; 0.3; at -3.5 -4.2 0.32
thing bench; 0.9; at 3.5 -3 0
thing tree; 4; at 8 6 0
thing tree; 4.4; at -8.5 6 0
thing tree; 3.8; at 8.5 -5 0
thing street lamp; 3; at 0.4 -5 0
thing person; 1.2; at 0 0 0

## living room | lounge | salon | sejour | séjour
cube Floor; 6 5 0.1; at 0 0 -0.05; light brown
cube Wall; 6 0.1 2.6; at 0 2.55 1.3; white
cube Side wall; 0.1 5 2.6; at -3.05 0 1.3; white
thing rug; 0.02; at 0 0.2 0
thing sofa; 0.95; at 0 1.9 0
thing armchair; 1; at 2.1 0.3 0; turn 0 0 -80
thing bookshelf; 1.9; at -2.2 2.25 0
thing lamp; 0.7; at 2.4 2.1 0
cube Coffee table; 1.1 0.6 0.35; at 0 0.3 0.2; brown; bevel 0.02
thing mug; 0.1; at 0.2 0.25 0.38
thing book; 0.05; at -0.2 0.35 0.38
thing vase; 1.1; at -2.6 -1.9 0
thing tv; 0.95; at 0 -2 0; turn 0 0 180
thing picture; 0.6; at 0.2 2.46 1.5

## bedroom | chambre
cube Floor; 5 4.6 0.1; at 0 0 -0.05; light brown
cube Wall; 5 0.1 2.6; at 0 2.35 1.3; light blue
cube Side wall; 0.1 4.6 2.6; at -2.55 0 1.3; light blue
thing bed; 1.1; at 0 1.15 0
thing nightstand; 0.55; at 1.25 1.95 0
thing nightstand; 0.55; at -1.25 1.95 0
thing lamp; 0.45; at 1.25 1.95 0.55
thing book; 0.05; at -1.25 1.95 0.55
thing wardrobe; 2; at -2.1 -0.4 0; turn 0 0 90
thing desk; 0.76; at 1.7 -1.2 0; turn 0 0 -90
thing chair; 0.95; at 1 -1.2 0; turn 0 0 90
thing computer; 0.5; at 1.75 -1.2 0.76; turn 0 0 -90
thing rug; 0.02; at -0.3 -1 0
thing picture; 0.6; at 0 2.27 1.5

## kitchen | cuisine
cube Floor; 5 4 0.1; at 0 0 -0.05; light grey
cube Wall; 5 0.1 2.6; at 0 2.05 1.3; beige
cube Side wall; 0.1 4 2.6; at -2.55 0 1.3; beige
thing fridge; 1.8; at -2 1.6 0
thing stove; 0.95; at 0.4 1.65 0
cube Cupboard; 1.1 0.6 0.86; at -0.9 1.7 0.43; white
cube Counter; 1.15 0.65 0.05; at -0.9 1.68 0.88; dark brown
cube Cupboard; 1.4 0.6 0.86; at 1.5 1.7 0.43; white
cube Counter; 1.45 0.65 0.05; at 1.5 1.68 0.88; dark brown
cube Upper cupboard; 3 0.35 0.7; at 0.9 1.85 1.9; white
thing dining set; 0.95; at 0.4 -0.6 0
thing bowl; 0.12; at 0.4 -0.6 0.76
thing teapot; 0.25; at 1.7 1.65 0.9
thing bottle; 0.32; at 1.2 1.7 0.9
thing pan; 0.08; at 0.4 1.6 0.95

## office | bureau de travail | workspace scene
cube Floor; 5 4 0.1; at 0 0 -0.05; grey
cube Wall; 5 0.1 2.6; at 0 2.05 1.3; white
thing desk; 0.76; at 0 1.3 0
thing computer; 0.5; at 0 1.3 0.76
thing chair; 0.95; at 0 0.5 0; turn 0 0 180
thing bookshelf; 1.9; at -1.7 1.75 0
thing vase; 1.1; at 1.8 1.5 0
thing lamp; 0.5; at -0.6 1.4 0.76
thing mug; 0.1; at 0.5 1.1 0.76
thing picture; 0.7; at 0 1.97 1.6
thing rug; 0.02; at 0 -0.6 0

## winter scene | winter | snow scene | hiver | paysage d'hiver
plane Snow; 30 30 0; at 0 0 0; white
thing house; 5; at -5 4 0; turn 0 0 20
thing snowman; 2; at 1.5 -1 0
thing christmas tree; 3.6; at 5 3 0
thing pine tree; 4.6; at 9 6 0
thing pine tree; 5; at 1 9 0
thing pine tree; 4.4; at -11 1 0
thing pine tree; 4.8; at 10 -3 0
thing street lamp; 3; at -2 -3 0
thing person; 1.8; at 3.2 -1.6 0; red
thing gift; 0.4; at 4.2 1.4 0

## birthday party | party | birthday | anniversaire | fête d'anniversaire
cube Floor; 6 5 0.1; at 0 0 -0.05; light brown
thing dining set; 0.95; at 0 0 0
thing birthday cake; 0.3; at 0 0 0.76
thing gift; 0.35; at -2 0.9 0; blue
thing gift; 0.45; at -2.1 0.2 0
thing gift; 0.3; at -1.7 -0.4 0; green
thing balloon; 2; at 2 1.2 0
thing balloon; 2.2; at 2.3 0.7 0; blue
thing balloon; 1.9; at 1.8 0.5 0; yellow
thing balloon; 2.1; at -2 1.6 0; purple
thing party hat; 0.25; at 0.5 -0.1 0.76

## space scene | space | espace
sphere Star; 0.12; at 0 0 6; white; glow; circle 14 radius 11
sphere Star; 0.1; at 0 0 9; white; glow; circle 10 radius 7
sphere Star; 0.12; at 0 0 2; white; glow; circle 12 radius 12
thing planet; 4; at -5 6 4
thing earth; 2.6; at 5 5 2
thing rocket; 3; at 0 -1 2; turn 0 30 0
thing ufo; 1.4; at 3.6 -2 5
thing satellite; 1.2; at -4 -2 7

## desert | désert
plane Sand; 34 34 0; at 0 0 0; #E3C07A
pyramid Pyramid; 9 9 6; at -5 9 3; #D8B26A
pyramid Pyramid; 6 6 4; at 5 11 2; #D8B26A
thing cactus; 2.4; at 5 1 0
thing cactus; 1.8; at -7 -3 0
thing cactus; 2.8; at 9 5 0
thing palm tree; 4; at 0 2 0
thing palm tree; 3.6; at 1.4 3 0; turn 0 0 60
cylinder Water; 3.4 2.4 0.05; at 0.6 0.4 0.02; turquoise; shiny
thing rock; 1; at -3 -1 0
thing rock; 0.7; at 4 -4 0

## garden | jardin
thing grass; 14
thing flower; 0.6; at -4 3 0; times 6 step 0.6 0 0
thing rose; 0.7; at 1.4 3 0; times 5 step 0.6 0 0
thing bush; 0.9; at -5 0 0
thing bush; 0.9; at 5.4 0 0
thing tree; 3.8; at -5 5 0
thing bench; 0.9; at 0 1 0
thing fountain; 2.2; at 0 -3 0
thing fence; 1; at -1.9 5.6 0
thing fence; 1; at 1.9 5.6 0
thing mushroom; 0.35; at 4 -3 0

## fireplace | cheminée | cheminee | chimney = 1.3
cube Left; 0.3 0.5 0.95; at -0.6 0 0.47; dark red
cube Right; 0.3 0.5 0.95; at 0.6 0 0.47; dark red
cube Top; 1.5 0.5 0.25; at 0 0 1.07; dark red
cube Shelf; 1.75 0.62 0.08; at 0 0 1.23; dark brown; bevel 0.01
cube Back; 0.95 0.06 0.95; at 0 0.22 0.47; black
cylinder Log; 0.13 0.13 0.7; at 0 -0.02 0.08; brown; turn 0 90 8
cylinder Log; 0.13 0.13 0.7; at 0 0.08 0.16; brown; turn 0 90 -10
cone Flame; 0.26 0.2 0.5; at 0 0.02 0.42; orange; glow
cone Flame; 0.16 0.14 0.32; at 0.17 0.02 0.33; yellow; glow; both sides
cube Hearth; 1.7 0.4 0.05; at 0 -0.42 0.025; dark grey

## camel | chameau | dromedary | dromadaire = 2.2
cube Body; 0.55 1.5 0.6; at 0 0 1.3; #C89B5A; bevel 0.18
sphere Hump; 0.45 0.55 0.6; at 0 -0.3 1.65; #C89B5A
sphere Hump; 0.45 0.55 0.6; at 0 0.35 1.65; #C89B5A
cylinder Leg; 0.14 0.14 1.1; at 0.17 0.58 0.55; #C89B5A; four corners
cube Foot; 0.2 0.24 0.1; at 0.17 0.58 0.05; brown; four corners
cylinder Neck low; 0.24 0.24 0.7; at 0 -0.95 1.4; #C89B5A; turn 60 0 0
cylinder Neck; 0.22 0.22 0.8; at 0 -1.2 1.8; #C89B5A; turn 8 0 0
cube Head; 0.26 0.55 0.26; at 0 -1.42 2.2; #C89B5A; bevel 0.07
cube Muzzle; 0.2 0.16 0.16; at 0 -1.72 2.15; light brown; bevel 0.05
sphere Eye; 0.07; at 0.13 -1.42 2.27; black; both sides
cone Ear; 0.08 0.08 0.14; at 0.09 -1.2 2.36; #C89B5A; both sides
cylinder Tail; 0.05 0.05 0.6; at 0 0.8 1.15; brown; turn 14 0 0

## monkey | singe = 0.8
sphere Body; 0.5 0.42 0.65; at 0 0 0.55; brown
sphere Belly; 0.36 0.2 0.45; at 0 -0.14 0.53; beige
sphere Head; 0.5 0.45 0.45; at 0 -0.03 1.05; brown
sphere Face; 0.36 0.2 0.32; at 0 -0.19 1.02; beige
sphere Ear; 0.2 0.07 0.2; at 0.28 0 1.08; beige; both sides
sphere Eye; 0.07; at 0.08 -0.28 1.08; black; both sides
cube Mouth; 0.14 0.02 0.02; at 0 -0.29 0.94; dark brown
cylinder Arm; 0.11 0.11 0.6; at 0.32 -0.05 0.6; brown; turn 0 -20 0; both sides
cylinder Leg; 0.13 0.13 0.4; at 0.17 -0.05 0.2; brown; both sides
sphere Foot; 0.17 0.28 0.1; at 0.17 -0.12 0.05; beige; both sides
cylinder Tail; 0.06 0.06 0.7; at 0 0.35 0.65; brown; turn -50 0 0

## snake | serpent = 0.3
torus Coil; 1.3 1.3 0.24; at 0 0 0.12; green; thin 0.09
torus Coil; 0.95 0.95 0.23; at 0 0 0.32; green; thin 0.12
torus Coil; 0.65 0.65 0.22; at 0 0 0.5; green; thin 0.17
cylinder Neck; 0.18 0.18 0.55; at 0 -0.22 0.8; green; turn 10 0 0
sphere Head; 0.3 0.42 0.22; at 0 -0.36 1.08; green
sphere Eye; 0.08; at 0.1 -0.46 1.15; yellow; both sides
cube Tongue; 0.03 0.2 0.01; at 0 -0.63 1.05; red
cone Tail; 0.18 0.18 0.5; at 0.62 0.25 0.12; green; turn -90 0 -30

## fox | renard = 0.55
cube Body; 0.36 0.85 0.36; at 0 0 0.52; orange; bevel 0.1
cube Chest; 0.26 0.1 0.26; at 0 -0.42 0.48; white; bevel 0.05
cylinder Leg; 0.09 0.09 0.38; at 0.12 0.32 0.19; dark brown; four corners
cube Head; 0.36 0.32 0.3; at 0 -0.55 0.82; orange; bevel 0.07
pyramid Muzzle; 0.2 0.2 0.3; at 0 -0.8 0.76; white; turn 90 0 0
sphere Nose; 0.06; at 0 -0.95 0.76; black
sphere Eye; 0.05; at 0.1 -0.72 0.88; black; both sides
pyramid Ear; 0.14 0.1 0.2; at 0.12 -0.5 1.05; orange; both sides
sphere Tail; 0.24 0.75 0.24; at 0 0.7 0.62; orange; turn -20 0 0
sphere Tail tip; 0.16 0.26 0.16; at 0 1.02 0.74; white; turn -20 0 0

## crocodile | alligator = 0.6
cube Body; 0.7 1.6 0.4; at 0 0 0.35; dark green; bevel 0.12
cube Snout; 0.42 0.95 0.16; at 0 -1.3 0.42; dark green; bevel 0.05
cube Jaw; 0.4 0.9 0.1; at 0 -1.28 0.24; green; bevel 0.03
cone Tooth; 0.05 0.05 0.1; at 0.18 -1.65 0.32; white; turn 180 0 0; times 5 step 0 0.15 0; both sides
sphere Eye; 0.14; at 0.15 -0.82 0.58; yellow; both sides
sphere Leg; 0.35 0.3 0.25; at 0.42 0.5 0.15; dark green; four corners
cone Tail; 0.55 0.35 1.7; at 0 1.55 0.32; dark green; turn -90 0 0
pyramid Scale; 0.12 0.16 0.12; at 0.12 -0.55 0.58; green; times 7 step 0 0.2 0; both sides

## bird | parrot | oiseau | perroquet = 0.3
sphere Body; 0.42 0.5 0.65; at 0 0 0.5; red; turn 18 0 0
sphere Head; 0.36; at 0 -0.12 0.95; red
sphere Cheek; 0.2 0.14 0.18; at 0.1 -0.24 0.95; white; both sides
sphere Eye; 0.06; at 0.13 -0.29 0.99; black; both sides
cone Beak; 0.14 0.14 0.22; at 0 -0.36 0.9; dark grey; turn 115 0 0
sphere Wing; 0.1 0.36 0.6; at 0.22 0.06 0.5; blue; turn 22 0 0; both sides
cube Tail; 0.16 0.05 0.6; at 0 0.3 0.12; yellow; turn 30 0 0; bevel 0.02
cylinder Leg; 0.04 0.04 0.2; at 0.08 -0.06 0.13; dark grey; both sides
cube Foot; 0.08 0.14 0.03; at 0.08 -0.1 0.02; dark grey; both sides

## owl | hibou | chouette = 0.4
sphere Body; 0.65 0.6 0.85; at 0 0 0.47; brown
sphere Belly; 0.46 0.2 0.6; at 0 -0.22 0.42; beige
sphere Head; 0.62 0.55 0.5; at 0 0 0.95; brown
cylinder Eye ring; 0.26 0.26 0.08; at 0.13 -0.25 0.98; beige; turn 90 0 0; both sides
sphere Eye; 0.17 0.1 0.17; at 0.13 -0.29 0.98; yellow; both sides
sphere Pupil; 0.08 0.06 0.08; at 0.13 -0.34 0.98; black; both sides
cone Beak; 0.09 0.09 0.14; at 0 -0.32 0.87; orange; turn 150 0 0
cone Ear; 0.12 0.1 0.2; at 0.2 -0.02 1.2; dark brown; both sides
sphere Wing; 0.14 0.4 0.62; at 0.32 0.02 0.48; dark brown; both sides
sphere Foot; 0.14 0.2 0.07; at 0.13 -0.18 0.04; orange; both sides

## snail | escargot = 0.05
sphere Body; 0.3 1.3 0.2; at 0 0 0.1; beige
sphere Neck; 0.22 0.3 0.45; at 0 -0.52 0.27; beige
torus Shell; 0.8 0.8 0.34; at 0 0.12 0.5; brown; turn 0 90 0; thin 0.2
sphere Shell middle; 0.36 0.4 0.4; at 0 0.12 0.5; dark brown
cylinder Horn; 0.03 0.03 0.24; at 0.06 -0.62 0.56; beige; turn 10 10 0; both sides
sphere Eye; 0.07; at 0.08 -0.64 0.68; black; both sides

## crab | crabe = 0.1
sphere Body; 1 0.7 0.42; at 0 0 0.35; red
cylinder Eye stalk; 0.05 0.05 0.24; at 0.14 -0.22 0.6; red; both sides
sphere Eye; 0.11; at 0.14 -0.22 0.74; black; both sides
cylinder Arm; 0.1 0.1 0.4; at 0.55 -0.3 0.42; red; turn 0 60 -40; both sides
sphere Claw; 0.34 0.24 0.3; at 0.78 -0.5 0.55; red; both sides
cone Pinch; 0.12 0.12 0.24; at 0.72 -0.52 0.75; red; both sides
cone Pinch; 0.12 0.12 0.24; at 0.86 -0.52 0.75; red; both sides
cylinder Leg; 0.06 0.06 0.5; at 0.58 0 0.2; dark red; turn 0 125 0; both sides
cylinder Leg; 0.06 0.06 0.5; at 0.55 0.16 0.2; dark red; turn 0 125 20; both sides
cylinder Leg; 0.06 0.06 0.5; at 0.48 0.3 0.2; dark red; turn 0 125 40; both sides

## tree house | treehouse | cabane | cabane dans un arbre = 5.5
cylinder Trunk; 0.7 0.7 4.2; on floor; brown
sphere Leaves; 2.8; at 0 0.3 5.6; green
sphere Leaves; 2.2; at 1.2 0.4 4.9; green; both sides
cylinder Branch; 0.2 0.2 1.6; at 0.7 0 3.4; brown; turn 0 50 0; both sides
cube Platform; 2.8 2.4 0.12; at 0 -0.5 2.4; light brown
cube Walls; 1.8 1.5 1.3; at 0 -0.4 3.1; orange
roof Roof; 2.2 2 0.7; at 0 -0.4 4.1; dark red
cube Door; 0.45 0.06 0.85; at -0.35 -1.17 2.9; dark brown
cube Window; 0.45 0.06 0.4; at 0.45 -1.17 3.2; light blue; shiny
cube Rail; 2.8 0.06 0.06; at 0 -1.66 2.95; brown
cube Rail post; 0.06 0.06 0.5; at -1.35 -1.66 2.7; brown; times 7 step 0.45 0 0
cube Ladder; 0.06 0.06 2.5; at 0.2 -1.95 1.2; dark brown; turn -8 0 0; both sides
cylinder Rung; 0.05 0.05 0.4; at 0 -2.08 0.3; dark brown; turn 0 90 0; times 7 step 0 0.045 0.32

## wall shelf | étagère murale | etagere murale = 0.3
cube Board; 1.2 0.28 0.04; at 0 0 0.24; brown; bevel 0.005
cube Bracket; 0.04 0.22 0.2; at 0.4 0.02 0.12; dark grey; both sides

## basketball | basket ball = 0.24
sphere Ball; 1; at 0 0 0.5; orange
torus Line; 1.01 1.01 0.03; at 0 0 0.5; black; thin 0.012
torus Line; 1.01 1.01 0.03; at 0 0 0.5; black; thin 0.012; turn 90 0 0
torus Line; 1.01 1.01 0.03; at 0 0 0.5; black; thin 0.012; turn 0 90 0

## lantern | lanterne = 0.4
cylinder Base; 0.6 0.6 0.1; on floor; black; bevel 0.02
cylinder Glass; 0.42 0.42 0.6; at 0 0 0.4; yellow; glow
cylinder Bar; 0.04 0.04 0.62; at 0 0 0.4; black; circle 4 radius 0.24
cone Top; 0.62 0.62 0.24; at 0 0 0.82; black
torus Handle; 0.32 0.32 0.04; at 0 0 1.05; black; turn 90 0 0; thin 0.05

## cannon | canon = 1.1
cylinder Barrel; 0.45 0.45 1.8; at 0 -0.25 0.75; black; metal; turn 78 0 0
torus Mouth; 0.5 0.5 0.12; at 0 -1.13 0.94; black; metal; turn 78 0 0; thin 0.1
sphere Back; 0.46; at 0 0.62 0.57; black; metal
cube Frame; 0.14 1.3 0.3; at 0.3 0.25 0.5; brown; both sides; bevel 0.03
cylinder Wheel; 0.9 0.9 0.12; at 0.46 -0.1 0.45; dark brown; turn 0 90 0; both sides
torus Wheel rim; 0.96 0.96 0.14; at 0.46 -0.1 0.46; black; turn 0 90 0; thin 0.05; both sides
sphere Ball; 0.3; at 0.75 -0.9 0.15; black
sphere Ball; 0.3; at 1.02 -0.75 0.15; black

## igloo = 2
dome Igloo; 3 3 1.6; at 0 0 0.8; white
cylinder Tunnel; 1.2 1.2 1; at 0 -1.6 0.3; white; turn 90 0 0
cylinder Opening; 0.85 0.85 0.06; at 0 -2.1 0.3; black; turn 90 0 0

## temple | greek temple = 12
cube Step; 8 5.4 0.25; on floor; light grey
cube Step; 7.6 5 0.25; at 0 0 0.37; light grey
cylinder Column; 0.5 0.5 3; at -3.3 -2.1 2; white; times 6 step 1.32 0 0
cylinder Column; 0.5 0.5 3; at -3.3 2.1 2; white; times 6 step 1.32 0 0
cylinder Column; 0.5 0.5 3; at 3.3 0 2; white; both sides
cube Hall; 5 2.8 3; at 0 0 2; beige
cube Door; 1 0.1 2; at 0 -1.42 1.5; dark brown
cube Beam; 7.6 5 0.4; at 0 0 3.7; white
roof Roof; 8 5.4 1.3; at 0 0 4.55; light grey

## statue = 3
cube Base; 1 1 0.8; on floor; dark grey; bevel 0.03
cylinder Leg; 0.2 0.2 0.8; at 0.13 0 1.2; light grey; both sides
cube Body; 0.55 0.32 0.7; at 0 0 1.9; light grey; bevel 0.1
sphere Head; 0.36 0.38 0.42; at 0 0 2.45; light grey
cylinder Arm; 0.14 0.14 0.65; at -0.34 0 1.9; light grey; turn 0 12 0
cylinder Raised arm; 0.14 0.14 0.8; at 0.42 0 2.45; light grey; turn 0 25 0
cone Torch; 0.2 0.2 0.3; at 0.62 0 2.95; light grey; turn 180 0 0
cone Flame; 0.16 0.16 0.3; at 0.62 0 3.2; gold; metal

## skateboard = 0.14
cube Board; 0.42 1.5 0.05; at 0 0 0.25; red; bevel 0.02
cube Nose; 0.42 0.3 0.05; at 0 -0.86 0.31; red; turn -25 0 0; bevel 0.02
cube Tail; 0.42 0.3 0.05; at 0 0.86 0.31; red; turn 25 0 0; bevel 0.02
cylinder Axle; 0.05 0.05 0.4; at 0 -0.52 0.13; light grey; metal; turn 0 90 0
cylinder Axle; 0.05 0.05 0.4; at 0 0.52 0.13; light grey; metal; turn 0 90 0
cylinder Wheel; 0.18 0.18 0.1; at 0.19 0.52 0.1; yellow; turn 0 90 0; four corners

## kite | cerf volant | cerf-volant = 1
cylinder Kite; 1 1 0.03; at 0 0 1.6; red; turn 90 0 0; sides 4
cube Stick; 0.03 0.04 1; at 0 0 1.6; brown
cube Stick; 1 0.04 0.03; at 0 0 1.6; brown
cylinder String; 0.015 0.015 1.1; at 0 0 0.55; white
cone Bow; 0.12 0.12 0.18; at 0.09 0 0.8; yellow; turn 0 -90 0; both sides
cone Bow; 0.12 0.12 0.18; at 0.09 0 0.45; blue; turn 0 -90 0; both sides

## pirate ship | sailing ship | ship | sailboat | bateau pirate | voilier | navire = 14
cube Hull; 1.6 4.4 0.9; at 0 0 0.6; brown; bevel 0.2
pyramid Bow; 1.5 0.9 1.3; at 0 -2.6 0.75; brown; turn 90 0 0
cube Deck; 1.4 4.2 0.06; at 0 0 1.06; light brown
cube Cabin; 1.5 1.1 0.6; at 0 1.6 1.36; dark brown; bevel 0.03
cylinder Mast; 0.14 0.14 3.6; at 0 -0.2 2.7; dark brown
cylinder Yard; 0.08 0.08 2.4; at 0 -0.28 3.9; dark brown; turn 0 90 0
cube Sail; 2.2 0.06 1.7; at 0 -0.36 3; white; bevel 0.02
cylinder Front mast; 0.12 0.12 2.6; at 0 -1.6 2.2; dark brown
cube Front sail; 1.6 0.06 1.2; at 0 -1.72 2.5; white; bevel 0.02
cube Flag; 0.6 0.03 0.36; at 0.34 -0.2 4.35; black
sphere Skull; 0.18 0.06 0.18; at 0.34 -0.22 4.36; white
cylinder Gun; 0.14 0.14 0.4; at 0.85 -0.9 0.75; black; turn 0 90 0; times 3 step 0 0.75 0; both sides

## spaceship | spacecraft | space ship | vaisseau | vaisseau spatial = 3
cone Hull; 1.1 0.7 3.2; at 0 0 0.8; light grey; metal; turn 90 0 0; tip 0.2
sphere Cockpit; 0.5 0.9 0.45; at 0 -0.15 1.12; dark blue; shiny
pyramid Wing; 1.9 1.3 0.12; at 1 0.85 0.75; red; both sides
cylinder Engine; 0.4 0.4 0.9; at 0.55 1.4 0.8; dark grey; turn 90 0 0; both sides
cylinder Fire; 0.32 0.32 0.1; at 0.55 1.88 0.8; light blue; glow; turn 90 0 0; both sides
cylinder Gun; 0.08 0.08 0.9; at 1.6 0.4 0.75; dark grey; turn 90 0 0; both sides
pyramid Fin; 0.1 0.7 0.7; at 0 1.2 1.35; red

## wheelbarrow | brouette = 0.7
cone Tray; 0.8 1.1 0.4; at 0 0 0.6; green; turn 180 0 0; tip 0.7; sides 4
cylinder Wheel; 0.5 0.5 0.12; at 0 -0.7 0.25; black; turn 0 90 0
cylinder Axle; 0.05 0.05 0.56; at 0 -0.7 0.28; dark grey; turn 0 90 0
cylinder Handle; 0.05 0.05 1.9; at 0.26 0.2 0.45; brown; turn 80 0 0; both sides
cylinder Leg; 0.05 0.05 0.4; at 0.26 0.35 0.2; dark grey; both sides

## pickaxe | pioche = 1
cylinder Handle; 0.09 0.09 1.5; at 0 0 0.75; brown
cone Point; 0.16 0.16 0.65; at 0.33 0 1.4; light grey; metal; turn 0 100 0; both sides
cube Middle; 0.2 0.16 0.2; at 0 0 1.43; dark grey; metal

## shovel | spade | pelle = 1.2
cylinder Handle; 0.07 0.07 1.2; at 0 0 1.05; brown
cylinder Grip; 0.07 0.07 0.3; at 0 0 1.66; brown; turn 0 90 0
cube Blade; 0.4 0.05 0.45; at 0 0 0.35; light grey; metal; bevel 0.02
cone Tip; 0.4 0.05 0.2; at 0 0 0.04; light grey; metal; turn 180 0 0

## scissors | ciseaux = 0.18
cube Blade; 0.1 0.03 1; at 0.1 0 1.05; light grey; metal; turn 0 10 0
cube Blade; 0.1 0.03 1; at -0.1 0.03 1.05; light grey; metal; turn 0 -10 0
sphere Screw; 0.09; at 0 -0.02 0.66; dark grey
torus Handle; 0.42 0.42 0.09; at 0.2 0 0.35; red; turn 90 0 0; thin 0.11; both sides

## wrench | spanner | clé plate = 0.2
cube Handle; 0.16 0.07 1.1; at 0 0 0.6; light grey; metal; bevel 0.02
cylinder Head; 0.44 0.44 0.1; at 0 0 1.3; light grey; metal; turn 90 0 0
cube Gap; 0.18 0.4 0.32; at 0 0 1.45; white
cut Head; with Gap
torus Ring; 0.36 0.36 0.1; at 0 0 0.12; light grey; metal; turn 90 0 0; thin 0.1

## paintbrush | brush | pinceau = 0.2
cylinder Handle; 0.1 0.1 1; at 0 0 0.5; red
cylinder Metal; 0.13 0.13 0.18; at 0 0 1.05; light grey; metal
cone Hair; 0.14 0.14 0.35; at 0 0 1.3; blue

## microphone | mic | micro = 1.5
cylinder Foot; 0.5 0.5 0.05; on floor; black
cylinder Stand; 0.04 0.04 1.3; on Foot; dark grey; metal
cone Handle; 0.12 0.12 0.35; at 0 0 1.5; black; turn 180 0 0; tip 0.7
sphere Head; 0.2 0.2 0.22; at 0 0 1.74; light grey; metal
torus Ring; 0.18 0.18 0.03; at 0 0 1.66; gold; thin 0.08

## radio = 0.25
cube Body; 1.2 0.4 0.75; on floor; orange; bevel 0.06
cylinder Speaker; 0.5 0.5 0.03; at -0.28 -0.2 0.36; dark brown; turn 90 0 0
cube Screen; 0.42 0.03 0.16; at 0.3 -0.2 0.52; beige
cylinder Knob; 0.13 0.13 0.06; at 0.19 -0.22 0.24; white; turn 90 0 0
cylinder Knob; 0.13 0.13 0.06; at 0.42 -0.22 0.24; white; turn 90 0 0
cylinder Antenna; 0.02 0.02 0.7; at 0.5 0.1 1.05; light grey; metal; turn 0 20 0

## keyboard | clavier = 0.04
cube Board; 1.8 0.65 0.08; on floor; dark grey; bevel 0.02
cube Key; 0.1 0.1 0.05; at -0.78 0.2 0.1; white; times 13 step 0.13 0 0
cube Key; 0.1 0.1 0.05; at -0.74 0.07 0.1; white; times 12 step 0.13 0 0
cube Key; 0.1 0.1 0.05; at -0.7 -0.06 0.1; white; times 12 step 0.13 0 0
cube Space; 0.8 0.1 0.05; at 0 -0.2 0.1; white
cube Side key; 0.18 0.1 0.05; at 0.66 -0.2 0.1; light blue; both sides

## watch | montre = 0.04
cylinder Case; 0.6 0.6 0.14; at 0 0 0.75; gold; metal; turn 90 0 0
cylinder Dial; 0.5 0.5 0.03; at 0 -0.08 0.75; white; turn 90 0 0
cube Hand; 0.03 0.02 0.2; at 0 -0.105 0.83; black
cube Hand; 0.14 0.02 0.03; at 0.07 -0.105 0.75; black
cube Strap; 0.34 0.05 0.55; at 0 0.02 1.25; brown; bevel 0.02
cube Strap; 0.34 0.05 0.55; at 0 0.02 0.27; brown; bevel 0.02
cylinder Crown; 0.08 0.08 0.08; at 0.33 0 0.75; gold; metal; turn 0 90 0

## ring | diamond ring | bague = 0.03
torus Ring; 1 1 0.14; at 0 0 0.5; gold; metal; turn 90 0 0; thin 0.06
cylinder Setting; 0.24 0.24 0.1; at 0 0 1.02; gold; metal
cone Diamond; 0.4 0.4 0.24; at 0 0 1.16; light blue; shiny; turn 180 0 0; sides 8
cone Top; 0.4 0.4 0.1; at 0 0 1.33; light blue; shiny; tip 0.6; sides 8

## diamond | gem | diamant | gemme = 0.5
cone Diamond; 1 1 0.7; at 0 0 0.35; light blue; shiny; turn 180 0 0; sides 8
cone Top; 1 1 0.26; at 0 0 0.83; light blue; shiny; tip 0.6; sides 8

## trash can | garbage can | bin | trash | dustbin | poubelle = 0.9
cone Can; 0.7 0.7 1; at 0 0 0.5; dark green; turn 180 0 0; tip 0.8
cylinder Lid; 0.76 0.76 0.08; at 0 0 1.02; dark grey; bevel 0.02
dome Top; 0.6 0.6 0.12; at 0 0 1.1; dark grey
cube Handle; 0.2 0.05 0.05; at 0 0 1.18; black

## sink | lavabo | évier = 0.9
cylinder Foot; 0.26 0.26 0.7; on floor; white
cube Basin; 0.8 0.6 0.24; at 0 0 0.78; white; shiny; bevel 0.08
sphere Water; 0.56 0.38 0.06; at 0 -0.03 0.9; light blue; shiny
cylinder Tap; 0.05 0.05 0.24; at 0 0.22 1; light grey; metal
cylinder Spout; 0.04 0.04 0.2; at 0 0.13 1.1; light grey; metal; turn 90 0 0

## vending machine | distributeur = 1.9
cube Machine; 1 0.8 1.9; on floor; red; bevel 0.03
cube Glass; 0.62 0.03 1.3; at -0.12 -0.4 1.12; black; shiny
cylinder Can; 0.09 0.09 0.17; at -0.35 -0.43 0.65; blue; times 5 step 0.115 0 0
cylinder Can; 0.09 0.09 0.17; at -0.35 -0.43 0.95; green; times 5 step 0.115 0 0
cylinder Can; 0.09 0.09 0.17; at -0.35 -0.43 1.25; orange; times 5 step 0.115 0 0
cylinder Can; 0.09 0.09 0.17; at -0.35 -0.43 1.55; yellow; times 5 step 0.115 0 0
cube Keypad; 0.15 0.03 0.25; at 0.35 -0.41 1.2; light grey
cube Slot; 0.5 0.03 0.18; at -0.12 -0.41 0.25; black

## mailbox | letter box | boîte aux lettres | boite aux lettres = 1.2
cube Post; 0.12 0.12 0.95; on floor; brown
cube Box; 0.4 0.75 0.3; at 0 0 1.05; blue
cylinder Top; 0.4 0.4 0.75; at 0 0 1.2; blue; turn 90 0 0
cube Flag; 0.03 0.2 0.12; at 0.22 0.1 1.42; red
cube Flag post; 0.03 0.04 0.35; at 0.22 0.18 1.25; red
cube Slot; 0.24 0.02 0.03; at 0 -0.38 1.2; black

## volcano | volcan = 60
cone Volcano; 6 6 3.2; on floor; dark brown; tip 0.28
cylinder Lava lake; 1.5 1.5 0.05; at 0 0 3.2; orange; glow
sphere Lava; 0.45 0.5 1.9; at 0.2 -1.45 2.1; orange; glow; turn -52 0 0
sphere Lava; 0.4 0.4 1.5; at -1.2 -0.6 2.4; orange; glow; turn -30 45 0
sphere Smoke; 1; at 0 0 4; grey
sphere Smoke; 1.3; at 0.35 0.1 4.8; light grey
sphere Smoke; 1.1; at -0.3 0.1 5.6; light grey

## sun | soleil = 3
sphere Sun; 1.4; at 0 0 1.4; yellow; glow
cone Ray; 0.24 0.24 0.5; at 0 0 2.45; orange; glow
cone Ray; 0.24 0.24 0.5; at 0 0 0.35; orange; glow; turn 180 0 0
cone Ray; 0.24 0.24 0.5; at 1.05 0 1.4; orange; glow; turn 0 90 0; both sides
cone Ray; 0.24 0.24 0.5; at 0.74 0 2.14; orange; glow; turn 0 45 0; both sides
cone Ray; 0.24 0.24 0.5; at 0.74 0 0.66; orange; glow; turn 0 135 0; both sides

## moon | lune = 3
sphere Moon; 2; at 0 0 1; light grey
cylinder Crater; 0.5 0.5 0.06; front of Moon, left 0.35, up 0.3; grey
cylinder Crater; 0.34 0.34 0.06; front of Moon, right 0.4, up 0.1; grey
cylinder Crater; 0.42 0.42 0.06; front of Moon, right 0.05, down 0.45; grey
cylinder Crater; 0.26 0.26 0.06; front of Moon, left 0.5, down 0.3; grey

## rainbow | arc en ciel | arc-en-ciel = 8
torus Red; 4 4 0.24; at 0 0 0; red; turn 90 0 0; thin 0.03
torus Orange; 3.55 3.55 0.24; at 0 0 0; orange; turn 90 0 0; thin 0.034
torus Yellow; 3.1 3.1 0.24; at 0 0 0; yellow; turn 90 0 0; thin 0.038
torus Green; 2.65 2.65 0.24; at 0 0 0; green; turn 90 0 0; thin 0.045
torus Blue; 2.2 2.2 0.24; at 0 0 0; blue; turn 90 0 0; thin 0.055
torus Purple; 1.75 1.75 0.24; at 0 0 0; purple; turn 90 0 0; thin 0.07
cube Cut off; 6 2 3; at 0 0 -1.5; white
cut Red; with Cut off
cube Cut off; 6 2 3; at 0 0 -1.5; white
cut Orange; with Cut off
cube Cut off; 6 2 3; at 0 0 -1.5; white
cut Yellow; with Cut off
cube Cut off; 6 2 3; at 0 0 -1.5; white
cut Green; with Cut off
cube Cut off; 6 2 3; at 0 0 -1.5; white
cut Blue; with Cut off
cube Cut off; 6 2 3; at 0 0 -1.5; white
cut Purple; with Cut off

## road | route = 0.1
cube Road; 6 30 0.1; at 0 0 0.05; dark grey
cube Line; 0.18 1.6 0.11; at 0 -13 0.055; white; times 9 step 0 3.2 0

## chess board | chessboard | echiquier | échiquier = 0.04
cube Board; 1.8 1.8 0.08; on floor; dark brown
cube Square; 0.2 0.2 0.02; at -0.7 -0.7 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.5 -0.5 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.7 -0.3 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.5 -0.1 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.7 0.1 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.5 0.3 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.7 0.5 0.085; beige; times 4 step 0.4 0 0
cube Square; 0.2 0.2 0.02; at -0.5 0.7 0.085; beige; times 4 step 0.4 0 0

## shoe | sneaker | chaussure | basket | trainers | sneakers = 0.12
cube Sole; 0.42 1.1 0.12; on floor; white; bevel 0.05
sphere Toe; 0.42 0.55 0.34; at 0 -0.3 0.22; blue
cube Heel; 0.36 0.45 0.42; at 0 0.28 0.32; blue; bevel 0.1
cube Middle; 0.35 0.5 0.28; at 0 0 0.26; blue; bevel 0.1
cube Lace; 0.24 0.04 0.03; at 0 -0.16 0.41; white; times 4 step 0 0.09 0.02
cylinder Hole; 0.26 0.32 0.03; at 0 0.27 0.53; black

## plate | assiette = 0.02
cylinder Foot; 0.5 0.5 0.04; on floor; white
cone Plate; 1.2 1.2 0.12; at 0 0 0.09; white; shiny; turn 180 0 0; tip 0.6
cylinder Inside; 0.8 0.8 0.02; at 0 0 0.15; light grey

## jar | pot de confiture | bocal | jam = 0.14
cylinder Jar; 0.7 0.7 0.85; on floor; dark red; shiny; bevel 0.08
cylinder Label; 0.71 0.71 0.35; at 0 0 0.42; white
cylinder Lid; 0.66 0.66 0.16; at 0 0 0.9; gold; metal; bevel 0.02

## basket of fruit | fruit basket | corbeille de fruits | panier de fruits = 0.25
cone Basket; 1.2 1.2 0.4; at 0 0 0.2; brown; turn 180 0 0; tip 0.75
sphere Apple; 0.4; at -0.25 -0.2 0.5; red; shiny
sphere Orange; 0.4; at 0.22 -0.24 0.5; orange
sphere Lemon; 0.36 0.5 0.36; at 0.2 0.2 0.5; yellow
sphere Green apple; 0.4; at -0.22 0.22 0.5; green; shiny
sphere Plum; 0.32; at 0 0 0.68; purple; shiny

## robot arm | bras robot | bras robotique | bras robotisé = 1.4
cylinder Base; 0.9 0.9 0.2; on floor; dark grey; metal; bevel 0.03
cylinder Turntable; 0.6 0.6 0.25; on Base; orange
cylinder Shoulder; 0.36 0.36 0.5; at 0 0 0.6; dark grey; turn 0 90 0
cube Lower arm; 0.24 0.26 1.1; at 0 -0.22 1.08; orange; turn 24 0 0; bevel 0.05
cylinder Elbow; 0.32 0.32 0.42; at 0 -0.45 1.58; dark grey; turn 0 90 0
cube Upper arm; 0.2 0.95 0.22; at 0 -0.9 1.72; orange; turn -16 0 0; bevel 0.05
cylinder Wrist; 0.22 0.22 0.3; at 0 -1.34 1.84; dark grey; turn 0 90 0
cube Hand; 0.3 0.1 0.12; at 0 -1.45 1.72; dark grey
cube Finger; 0.05 0.08 0.32; at 0.12 -1.45 1.52; light grey; metal; both sides

## headstone cross | cross | croix = 1.6
cube Cross; 0.24 0.18 1.6; on floor; light grey; bevel 0.02
cube Arm; 0.95 0.18 0.24; at 0 0 1.12; light grey; bevel 0.02

## battery | pile | batterie = 0.05
cylinder Battery; 0.5 0.5 0.75; on floor; black
cylinder Top; 0.5 0.5 0.3; on Battery; gold; metal
cylinder Contact; 0.18 0.18 0.08; on Top; light grey; metal

## stage | podium | winners podium = 1
cube First; 1 1 1; at 0 0 0.5; gold
cube Second; 1 1 0.7; at -1 0 0.35; light grey
cube Third; 1 1 0.45; at 1 0 0.225; orange
text 1; 0.6; at 0 -0.52 0.55; white; turn 90 0 0
text 2; 0.5; at -1 -0.52 0.38; dark grey; turn 90 0 0
text 3; 0.35; at 1 -0.52 0.24; white; turn 90 0 0

## harbour | harbor | port | beach | plage
plane Sea; 30 16 0; at 0 -8 0; blue; shiny
plane Sand; 30 14 0; at 0 7 0; #E3C07A
thing palm tree; 5; at -6 5 0
thing palm tree; 4.4; at 7 7 0; turn 0 0 90
thing palm tree; 4.8; at 9 4 0; turn 0 0 200
thing umbrella; 2.4; at 0 3 0
cube Towel; 0.8 1.8 0.03; at 1 2.4 0.02; red
cube Towel; 0.8 1.8 0.03; at -1.1 2.4 0.02; blue
thing football; 0.3; at 3 2 0
thing crab; 0.25; at -3 1.4 0
thing bucket; 0.35; at 2.2 3.4 0
thing pirate ship; 5; at -5 -7 0; turn 0 0 60
thing shark; 1; at 6 -4 -0.4; turn 0 0 -50
thing person; 1.75; at -3.6 3.6 0
