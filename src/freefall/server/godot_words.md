# What the parts of Godot's window and its words mean, for uimap.py.
# words (a regular expression) | panel, button, menu or word | its name in Godot | what it is or does: a word's is a sentence of its own, the others go on after the name
# A panel is looked up in the real Godot by a test, and where it is on the screen is read from the window that is open.
scene (?:dock|tree|panel|tab|list|window)|(?:node|scene)s? (?:tree|list)|tree|list of (?:the )?nodes|hierarchy|arbre(?: de sc[èe]ne)? | panel | Scene | has all the nodes of the scene you are making, one under the other. The plus at its top adds one
(?:all )?(?:of )?my (?:other )?(?:scenes|levels|scripts|pictures|sounds)|all (?:the |my )?(?:scenes|levels|scripts)|(?:my |the )?files?(?: list| tree| browser)?|file ?system(?: dock| panel| tab)?|(?:my |the )?(?:project )?files|assets?(?: folder)?|syst[èe]me de fichiers|fichiers | panel | FileSystem | has all files of your project. You can drag pictures and sounds in here from Windows
inspector(?: dock| panel| tab)?|(?:the )?properties(?: panel)?|inspecteur | panel | Inspector | has every setting of the node you clicked, such as its picture, size and color
signals?(?: dock| panel| tab| list)|signaux | panel | Signals | shows what the node you clicked can tell other nodes, for example that a button was pressed. A double-click on one connects it
groups?(?: dock| panel| tab| list)?|groupes? | panel | Groups | shows the groups the node you clicked belongs to. A group is a label, so that a script can talk to all enemies at once
(?:the )?undo history|history of (?:what i did|changes)|history(?: dock| panel| tab)?|historique | panel | History | has all you did, step by step. A click on an older step goes back to it
import(?: dock| panel| tab| settings)?|importer | panel | Import | sets how a picture or sound you clicked under FileSystem comes into the game, for example that a sound repeats
output(?: dock| panel| tab| window)?|console|log|sortie | panel | Output | shows what the game prints, and what goes wrong while it runs
(?:the )?(?:profiler|monitors?|video ram|stack trace|breakpoints)|(?:my |the )?(?:errors?|mistakes|warnings)(?: list)?|debugger(?: dock| panel| tab)?|d[ée]bogueur|errors?(?: list| panel| tab) | panel | Debugger | shows the mistakes of the running game, where they are in the script, and how much time and memory it takes
audio(?: dock| panel| tab| mixer| bus(?:es)?)?|(?:sound )?mixer|mixeur | panel | Audio | is the mixer. It sets how loud the music and the sounds are, each on its own bus
animation(?: dock| panel| tab| editor| timeline)?|timeline | panel | Animation | is where movements are made, as keys on a time line. It works with an AnimationPlayer node
shader(?: editor| panel| tab)|[ée]diteur de shaders? | panel | Shader Editor | is where the look of a surface is programmed
2 ?d(?: view| editor| tab| screen| button)?|vue 2 ?d | panel | 2D | is the flat view, for 2D games and menus
3 ?d(?: view| editor| tab| screen| button)?|vue 3 ?d | panel | 3D | is the view into the room, for 3D games
script(?: editor| view| tab| screen)|code editor|[ée]diteur de script | panel | Script | is where the code is written
game(?: view| tab| screen| panel)|vue du jeu | panel | Game | shows the game while it runs, inside the editor
asset (?:store|library|lib)|biblioth[èe]que d'assets|store | panel | Asset Store | has free pictures, tools and whole projects by others, ready to download
nodes?|n(?:œ|oe)uds? | word | Node | A node is the smallest piece of a game: a picture, a sound, a body, a timer. Everything in Godot is built from nodes, one under the other.
scenes? | word | Scene | A scene is a group of nodes saved as one file: a player, an enemy, a level. A scene can be put into another one as often as you like.
signals? | word | Signal | A signal is a message a node sends when something happens, such as “pressed” or “body entered”. A script listens to it.
scripts?|gd ?scripts? | word | Script | A script is the code that tells one node what to do. Godot's own language for it is GDScript.
resources? | word | Resource | A resource is a piece of data that nodes use, such as a picture, a font, a shape or a material. It is saved as a file or inside the scene.
auto ?loads?|singletons? | word | Autoload | An autoload is a script or scene that is always there, in every scene, for example for the score. It is set in Project > Project Settings, in the tab Globals.
instances?|instantiat\w+|instanc\w+ | word | Instance | An instance is one copy of a scene inside another scene. Change the scene, and all its copies change too.
input map|input actions? | word | Input Map | The Input Map gives names to keys, such as “jump” for the space bar. Scripts ask for the name, so a key can be changed later. It is in Project > Project Settings.
(?:the )?main scene | word | Main Scene | The main scene is the one the game starts with. It is chosen in Project > Project Settings, under Application > Run.
collision (?:shapes?|box(?:es)?)|hit ?box(?:es)? | word | CollisionShape2D | A collision shape is the outline a body or an area really has. Without one, things fall through each other.
collision layers? | word | Collision Layer | The collision layers say what a thing is: layer 1 may be the ground, layer 2 the enemies. The mask says which layers it bumps into.
physics bod(?:y|ies) | word | Physics Body | A physics body is a thing that can bump into others. CharacterBody is moved by your script, RigidBody falls and rolls by itself, StaticBody never moves.
delta | word | delta | Delta is the time since the last frame, in seconds. A speed times delta is the same on slow and fast PCs.
(?:the )?viewport | word | Viewport | The viewport is the picture the game draws, and the area in the middle where you see the scene.
tile ?maps?|tile ?sets? | word | TileMapLayer | A tile map is a level painted from small square pictures. The pictures together are the tile set.
export templates?|templates? | word | Export Templates | Export templates are the ready parts Godot needs to make a finished game. They are fetched once, under Editor > Manage Export Templates.
(?:reset|restore|default) (?:the |my )?(?:layout|panels|docks|window)|(?:the )?default layout | menu | Default | puts every panel back in its place
(?:take |make )?(?:a |the )?screenshot(?: of (?:the editor|godot))? | menu | Take Screenshot | takes a picture of the editor
(?:toggle |go )?full ?screen(?: mode)?|plein [ée]cran | menu | Toggle Fullscreen | makes the editor fill the screen, and back
project settings|(?:the )?(?:project )?settings (?:of|for) (?:the |my )?(?:project|game)|param[èe]tres du projet|r[ée]glages du projet | menu | Project Settings | has all settings of your game: its window, its keys, its physics
(?:godot|editor|godot's) (?:settings|preferences|options)|preferences|param[èe]tres de l'[ée]diteur | menu | Editor Settings | sets how Godot itself looks and works
(?:the )?input map|(?:the )?(?:key ?bindings?|controls)(?: settings)? | panel | Input Map | gives names to the keys and buttons your game listens to
(?:the )?(?:handbook|documentation|docs|help|manual) | menu | Search Help | is Godot's whole handbook, on your PC
(?:the )?export(?: window| dialog| option| menu| settings)? | menu | Export | makes a finished game that others can start without Godot
plug-?ins?|add-?ons?|extensions? | word | Addons | Addons are tools by others that add something to Godot. They come from the Asset Store. It is in Project > Project Settings, the tab Addons, that they are turned on.
(?:play|run|start)(?: the game| project| game)? (?:button|icon|triangle)|(?:play|run) button | button | Run Project | starts your game from its main scene
(?:stop|square) (?:button|icon) | button | Stop Running Project | ends the game that runs
pause (?:button|icon) | button | Pause Running Project | holds the game still, so that you can look at its values
(?:play|run) (?:this |the |current )*scene (?:button|icon) | button | Run Current Scene | starts only the scene you see
(?:movie|clapper|film)(?: maker)?(?: mode| button| icon)? | button | Enable Movie Maker mode | writes the game to a video file while it runs
(?:plus|add node)(?: button| icon| sign)? | button | Add Child Node | adds a node under the one you clicked
(?:chain|link|instantiate)(?: button| icon)? | button | Instantiate Child Scene | puts a scene you saved into this one
select(?: tool| mode| button)?|arrow (?:tool|button) | button | Select Mode | only selects: nothing moves by accident
transform (?:tool|mode|button) | button | Transform Mode | selects, moves and turns in one: drag to move, with Ctrl it turns
move(?: tool| mode| button)? | button | Move Mode | moves what you clicked. With Ctrl held it goes in steps
rotate(?: tool| mode| button)? | button | Rotate Mode | turns what you clicked. With Ctrl held it goes in steps
scale(?: tool| mode| button)? | button | Scale Mode | makes what you clicked bigger or smaller
ruler(?: tool| mode| button)? | button | Ruler Mode | measures the distance between two points
lock(?: tool| button| icon)? | button | Lock Selected Node | holds what you clicked in its place, so that nobody moves it by accident
group (?:tool|button|icon) | button | Group Selected Node | keeps a node and all that is under it together: a click on one takes all
(?:snap|magnet)(?:ping)?(?: tool| button| mode| icon)? | button | Use Snap | makes things move in steps, so that they line up
distraction free(?: mode)? | button | Distraction Free Mode | hides the panels, so that only the view stays. The same button brings them back
(?:sun|sunlight)(?: button| icon) | button | Toggle preview sunlight | gives the 3D view a light while you build. It is not in your game
(?:environment|sky)(?: button| icon) | button | Toggle preview environment | gives the 3D view a sky while you build. It is not in your game
(?:godot's |the )?(?:language|langue)(?: (?:of|de) (?:the )?(?:godot|editor|menus?|l'[ée]diteur))? | word | Language | Godot's own language is one setting of the editor. It is in Editor > Editor Settings, under Interface > Localization: Editor Language.
(?:the )?grid(?: button| icon)? | word | Grid | The grid is the net of lines in the 2D and 3D views, to place things evenly. It is in the menu View above the picture, under Grid. In 2D, Shift + G makes things snap to it.
(?:start|run|play|launch|test)s? (?:the |my )?(?:game|project) | button | Run Project | starts your game from its main scene
(?:stop|end|quit|close)s? (?:the |my )?(?:running )?(?:game|project) | button | Stop Running Project | ends the game that runs
(?:physics|collision) layers?(?: names?)? | word | Physics Layers | Physics layers say who can bump into whom: a body is on some layers and looks at others. Their names are set in Project > Project Settings, under Layer Names. It is in the Inspector of a body, under Collision.
remote(?: tab| tree| view| scene tree)? | word | Remote | Remote is a second list in the Scene panel. It comes while the game runs, and shows the nodes of the running game.
_?process(?: function)? | word | Process | Process runs once for every picture, as fast as the PC can. It is for what you see, such as animations and the score.
_?physics[ _]process(?: function)? | word | Physics Process | Physics process runs at an even beat, 60 times a second. It is for whatever moves and bumps into things.
(?:the )?(?:default )?(?:clear|background) colou?r(?: of (?:the |my )?game)? | word | Background Color | The background color is what is seen where nothing is drawn. It is in Project > Project Settings, under Rendering > Environment: Default Clear Color.
key ctrl d | word | Ctrl + D | Ctrl + D makes a copy of the node you clicked.
key f2 | word | F2 | F2 gives the node you clicked another name.
key f9 | word | F9 | F9 sets a red dot beside the line in the script: the game stops there, and you can look at its values.
key delete | word | Delete | Delete removes the node you clicked. Ctrl + Z brings it back.
key f | word | F | F brings what you clicked into the middle of the view.
key ctrl k | word | Ctrl + K | Ctrl + K turns the lines you marked in the script into a comment, and back.
key space | word | Space | Hold the space bar and move the mouse to push the 2D view around.
anchors?(?: preset)? | word | Anchors | An anchor holds a button or a text at one side of the screen, however big the window is. Click a Control node: the anchors are then in the toolbar above the 2D view, and in the Inspector under Layout.
(?:pack|compress) (?:the |my )?project (?:as|into|to) (?:a )?zip | menu | Pack Project as ZIP | puts your whole project into one ZIP file, to keep or to give away
sprites? | word | Sprite | A sprite is a picture in your game: the node Sprite2D shows one picture, AnimatedSprite2D a row of them.
ray ?casts? | word | Raycast | A raycast is an invisible line that tells what it hits first, for example the ground or a wall. The nodes are RayCast2D and RayCast3D.
spawners? | word | Spawner | A spawner is not a part of Godot: it is a node of your own with a script that makes new enemies or coins.
version control(?: settings)? | menu | Version Control Settings | connects your project with Git
(?:eye|eyes)(?: icon| button| symbol)? | word | Eye | The eye beside a node hides it and shows it again. It is only for what you see: the node stays in the game.
pin(?: button| icon)? | word | Pin | The pin keeps something in its place: in the bottom panel it stays open while you click elsewhere, and beside an animation it stays with that player.
plus(?: sign)?(?: at the top)? | button | Add Child Node | adds a node under the one you clicked
v[ -]?sync | word | VSync | VSync makes the game wait for the screen, so that the picture does not tear. It is in Project > Project Settings, under Display > Window > Vsync.
(?:the )?(?:fps|frames per second|frame rate) | word | FPS | FPS is how many pictures the game draws in a second. While the game runs it stands in the Debugger, under Monitors.
animation player | word | AnimationPlayer | An AnimationPlayer is a node that plays movements you recorded. Add it like any node, and click it: its Animation panel opens at the bottom.
