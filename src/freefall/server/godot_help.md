# How things are done in Godot 4, for “how do I …” (uimap.py).
# words in the question (a regular expression) | the way | what Apollo does when he is told so
# The first line that fits is told. A test looks up every “Menu > Command”, every setting and every node in the real Godot.
loop .*animation|animation .*(?:loop|repeat)|repeat .*animation | Open the animation in the Animation panel and press the round arrow at its right, beside the length. Then it starts again by itself. |
(?:see|show|know|find) .*(?:fps|frame ?rate|frames per second) | Start the game, then open the Debugger panel at the bottom and its tab Monitors. | show the debugger
(?:make|makes|get) (?!.*(?:text|font|label|window|editor|panel|view|inspector)).*(?:bigger|smaller|larger|taller|wider)|(?:scale|resize) (?:a |the |my )?(?:node|sprite|enemy|player|picture|object) | Click it and press R, then drag it in the view. Or write a number at Scale in the Inspector, under Transform. | make the player bigger
dark (?:mode|theme)|light (?:mode|theme)|theme (?:of|for) (?:the )?(?:editor|godot)|th[èe]me|mode sombre | Open Editor > Editor Settings, under Interface > Theme, and choose another Color Preset. | open the editor settings
(?:zoom|move|pan|scroll).*2 ?d|2 ?d.*(?:zoom|move around) | The mouse wheel zooms. Hold the middle mouse button, or the space bar, and move the mouse to push the view. |
(?:two|several|more|many|multiple) scenes|another scene (?:too|as well) | Open them one after the other: each gets a tab of its own above the view. |
(?:restart|reload) (?:godot|the editor|the project) | Choose Project > Reload Current Project. Save your scenes first. | reload the project
(?:comment|uncomment)(?:ing|s)? .*(?:lines?|code)|commenter | Mark the lines in the script and press Ctrl + K. The same keys bring them back. |
background colou?r|clear colou?r|couleur (?:de |du )fond | Open Project > Project Settings, under Rendering > Environment, and change Default Clear Color. | make the background blue
colou?r (?:of|on)|(?:change|set|paint) .*colou?r|material|\bpaint|couleur | In 3D click the mesh, choose a new StandardMaterial3D as its material in the Inspector, and change Albedo. In 2D change Modulate. | make the player red
(?:import|bring in|load|put).*(?:3d )?(?:models?|mesh|glb|gltf|blender)|blender .*(?:model|file) | Drag the file into FileSystem: GLB is best. Then drag it from there into the 3D view. |
(?:rename|name of|change .*name).*(?:game|project) | Open Project > Project Settings, under Application > Config: Name is there. | rename the game to space cat
gravit[ée]e? | Open Project > Project Settings, under Physics > 2D or Physics > 3D, and change Default Gravity. For one body alone, Gravity Scale is in the Inspector. | show me the setting for gravity
(?:panels?|docks?|layout|windows?|tabs?) .*(?:back|gone|disappeared|missing|reset|lost)|(?:reset|restore) .*(?:layout|panels?|docks?)|(?:inspector|scene tree|file ?system) (?:back|is gone|disappeared) | Choose Editor > Editor Layout > Default: every panel goes back to its place. One panel alone is under Editor > Editor Docks. |
(?:connect|use|make|add).*signals?|signals?.*connect|connecter? .*signal | Click the node, open the Signals panel beside the Inspector, double-click the signal, and choose the node whose script shall hear it. | show the signals
(?:attach|add|create|write|put|make).*(?:scripts?|code)|(?:program|code) (?:it|something|a |the |my )|ajouter .*script | Click the node, then the scroll with the plus at the top of the Scene panel. Choose Create, and the script opens. | add a script to the player
(?:controller|gamepad|joystick|joypad|manette) | Open Project > Project Settings, the tab Input Map. Click the plus beside an action and press the button on your controller. | open the input map
(?:add|set|change|use|bind|make|map|new).*(?:keys?|controls?|buttons? of the keyboard|input|touches?)\b(?!.*anim) | Open Project > Project Settings, the tab Input Map. Type a name, press Add, then the plus beside it, and press the key. | open the input map
full ?-?screen|plein [ée]cran | Open Project > Project Settings, under Display > Window, and set Mode to Fullscreen. |
(?:stretch|scale|fit|resize).*(?:screen|window|game|resolution)|(?:different|other|every) (?:screen|resolution)s? | Open Project > Project Settings, under Display > Window > Stretch, and set Mode to canvas_items. Then the game grows with its window. |
(?:window|game|screen).*(?:size|bigger|smaller|resolution|width|height)|(?:size|resolution) of (?:the |my )?(?:window|game|screen)|taille de la fen[êe]tre | Open Project > Project Settings, under Display > Window, and change Viewport Width and Viewport Height. | set the window size to 1280 by 720
pixel ?art|blurry|\bblur\b|(?:sharp|crisp)(?:er)? (?:pixels?|pictures?|sprites?)|flou | Open Project > Project Settings, under Rendering > Textures, and set Default Texture Filter to Nearest. |
gravity|gravit[ée] | Open Project > Project Settings, under Physics > 2D or Physics > 3D, and change Default Gravity. For one body alone, change its Gravity Scale in the Inspector. |
(?:main|first|start(?:ing)?) scene|sc[èe]ne principale | Open Project > Project Settings, under Application > Run, and choose the Main Scene. Or right-click the scene under FileSystem and choose Set as Main Scene. | make this the main scene
(?:icon|ic[ôo]ne)(?!.*node) | Open Project > Project Settings, under Application > Config, and choose the Icon. |
(?:name|title|rename).*(?:my |the )?(?:game|project)|nom du (?:jeu|projet) | Open Project > Project Settings, under Application > Config, and change the Name. | call the game Cat Run
(?:add|install|enable|turn on|use|get).*(?:plugins?|add-?ons?|extensions?)|extension | Get it in the Asset Store at the top and press Download, then Install. Turn it on in Project > Project Settings, the tab Addons. | open the asset store
auto ?load|singleton|global (?:script|variable)|between scenes|variables? .*(?:scenes|everywhere) | Open Project > Project Settings, the tab Globals, and add your script under Autoload. It is then there in every scene. |
(?:export|publish|release|build|share|exe\b|\.exe|finished game|send).*(?:web|browser|html|itch) | Choose Project > Export, press Add, and take Web. It needs the templates from Editor > Manage Export Templates once. |
(?:export|publish|release|build|share|exe\b|\.exe|finished game|send|exporter) | Choose Project > Export, press Add, take Windows Desktop, then Export Project. The first time it needs the templates from Editor > Manage Export Templates. | open the export window
android|phone|mobile|t[ée]l[ée]phone | Choose Project > Export, press Add, and take Android. It needs Android's own tools first: their places are set in Editor > Editor Settings, under Export > Android. |
(?:see|show|view|display).*(?:collision|hit ?box|shapes?)|voir .*collision | Turn on Debug > Visible Collision Shapes. Then start the game: every shape is drawn. | turn on visible collision shapes
(?:run|start|play|test|launch|try).*(?:this|the current|only|one|single).*(?:scene|level) | Press F6. It runs only the scene you see. F8 stops it. | run this scene
(?:run|start|play|test|launch|try)(?: .*)? (?:game|project|it|jeu|level|scene)|lance[rz]? .*(?:jeu|projet)|d[ée]marre[rz]? .*jeu | Press F5, or the triangle at the top right. F6 runs only this scene, and F8 stops it. | run the game
(?:stop|close|end).*(?:game|jeu) | Press F8, or the square at the top right. | stop the game
break ?points?|pause .*(?:code|script|line)|step through|debug(?:ger)?\b | Click left of the line's number in the script, or press F9: a red dot. The game stops there, and the Debugger shows every value. |
(?:see|find|read|fix|what).*(?:errors?|mistakes?|wrong)|erreurs? | Look at the Debugger at the bottom: a double-click on a mistake goes to its line. The Output beside it shows what was printed. | what does the error say
print|write .*(?:console|output) | Write print() in a script with what you want to know. It appears in the Output panel while the game runs. | show the output
(?:camera).*(?:follow|player|joueur)|(?:follow|suivre) .*(?:player|joueur) | Put a Camera2D under the player in the Scene panel. It then goes where the player goes. Position Smoothing in the Inspector makes it softer. | make the camera follow the player
(?:move|turn|rotate|look|fly|navigate|control|zoom|get closer|walk).*(?:view|camera|around|3 ?d)|bouger la (?:vue|cam[ée]ra) | Hold the right mouse button in the 3D view, look around with the mouse and fly with W, A, S and D. The wheel zooms, the middle button turns the view. |
(?:see|focus|center|find) (?:on )?(?:the |my )?(?:selected|node|object)|jump to (?:the |my )?(?:node|object) | Click it in the Scene panel, put the mouse over the view and press F. |
anim(?:ation|ate|er)|make .* move (?:by itself|back and forth) | Add an AnimationPlayer node, press Animation > New in the Animation panel at the bottom, then change something and click the key beside it in the Inspector. | show the animation panel
sprite ?sheet|frames? of (?:a |the )?(?:animation|sprite)|walk(?:ing)? animation | Use an AnimatedSprite2D: give it new Sprite Frames in the Inspector, then add your pictures in the SpriteFrames panel at the bottom. |
tile ?(?:map|set)s?|paint (?:a |the |my )?level | Add a TileMapLayer, give it a new Tile Set in the Inspector, and drag your picture into the TileSet panel at the bottom. Then paint in the TileMap panel. |
(?:loop|repeat).*(?:music|sound|song|audio)|(?:music|sound|song|audio).*(?:loop|repeat|again)|en boucle | Click the sound under FileSystem, open the Import panel beside the Scene panel, turn Loop on and press Reimport. | show the import panel
(?:music|sounds?|audio|song|musique|sons?)\b.*(?:loud|quiet|volume)|(?:volume|louder|quieter) | Open the Audio panel at the bottom and move the slider of its bus, or change Volume Db of the player node in the Inspector. | open the audio panel
(?:music|sounds?|audio|song|musique|\bsons?\b) | Drag the file into FileSystem, add an AudioStreamPlayer, and drop the sound on its Stream in the Inspector. Autoplay starts it with the scene. |
(?:picture|image|sprite|texture|png|drawing|photo).*|mettre une image | Drag the picture from Windows into FileSystem, then from there into the 2D view: a Sprite2D is made. |
(?:import|bring in|load|add).*(?:files?|assets?|models?|glb|fbx|blend) | Drag the file from Windows into the FileSystem panel. Godot brings it in by itself, and you can drag it into the scene. |
(?:font|text).*(?:size|bigger|smaller|colou?r)|(?:size|colou?r) of (?:the |a |my )?(?:text|font|label) | Click the Label, and open Theme Overrides in the Inspector: Font Sizes and Colors are there. |
(?:text|label|score|words?)\b.*(?:screen|game|show)|(?:show|write|display|add) (?:some |a |the |my )?(?:text|label|score) | Put a Label under a CanvasLayer and write in its Text in the Inspector. The CanvasLayer keeps it on the screen when the camera moves. | add a score
(?:button|menu)s?\b | Add a Button inside a Control node and write its Text in the Inspector. Its signal pressed says when it is clicked. | add a main menu
(?:center|anchor|corner|place).*(?:ui|control|label|text|button|menu) | Click the Control node, then the anchor menu in the toolbar above the 2D view, and choose the place, for example Center. |
(?:collision|collide|bump|fall(?:s|ing)? through|solid|walls?)|hit ?box | Every body needs a CollisionShape2D under it: add one, and choose a new shape beside Shape in the Inspector. | make the ground solid
(?:shadows?|ombres?) | Click the light and turn Shadow on in the Inspector. |
(?:sky|background|fog|glow|environment|ciel) | In 3D add a WorldEnvironment and give it a new Environment in the Inspector: sky, fog and glow are in there. In 2D use a Sprite2D or a Parallax2D. | add a sky
(?:lights?|sun|lamp|lumi[èe]re|dark) | Add a DirectionalLight3D for the sun or an OmniLight3D for a lamp. In 2D it is a PointLight2D. | add a sun
particles?|smoke|fire|explosion|rain|snow | Add a GPUParticles2D or GPUParticles3D and give it a new ParticleProcessMaterial in the Inspector. | add some rain
(?:save|make|turn|create).*scene.*(?:out of|from|with|of)|(?:node|branch|this|it) .*(?:own|separate|into a|a|as a) scene | Right-click the node in the Scene panel and choose Save Branch as Scene. Then it can be used many times. |
(?:put|add|insert|instance|instantiate|use|place).*scene.*(?:in|into|inside|another|to)|many (?:enemies|coins)|again and again | Click the chain at the top of the Scene panel, or press Ctrl + Shift + A, and choose the scene. |
(?:new|add|make|create).*(?:scene|level)|nouvelle sc[èe]ne | Press Ctrl + N for a new scene, choose what it starts with, and save it with Ctrl + S. | make a new level
(?:change|go|switch|load).*(?:scenes?|levels?)\b | In a script write get_tree().change_scene_to_file() with the path of the scene. | go to the next level when the player touches the door
timer|wait|delay|after .*seconds?|every .*seconds? | Add a Timer, set its Wait Time and Autostart in the Inspector, and connect its signal timeout. |
(?:rename|renommer) | Click it in the Scene panel and press F2. | rename it to hero
(?:duplicate|copy|dupliquer|clone) | Click it and press Ctrl + D. | duplicate it
(?:delete|remove|supprimer|effacer).*(?:node|object|it|this|n[œo]e?ud)? | Click it in the Scene panel and press Delete. Ctrl + Z brings it back. |
(?:group|parent|child|under|inside) .*(?:nodes?|another|other)|(?:make|put).*(?:child|parent|under) | Drag the node onto the other one in the Scene panel. It then moves with it. |
(?:hide|invisible|show again|visible|cacher) | Click the eye beside its name in the Scene panel. | hide the enemy
(?:lock|not move|stop .*moving by accident) | Click it and press the lock in the toolbar above the view, or Ctrl + L. |
(?:grid|snap|align|exact(?:ly)? place) | Turn on the magnet with the grid in the toolbar above the 2D view, or press Shift + G. The three dots beside it set its steps. |
(?:in front|behind|on top of|order|z.?index) | The lower one in the Scene panel is drawn on top. Or give it a higher Z Index in the Inspector, under Ordering. |
(?:random|hasard) | In a script randi_range() gives a random whole number and randf_range() one with decimals. |
(?:save|enregistrer|sauvegarder)(?!.*(?:score|progress|game data)) | Press Ctrl + S. All open scenes at once: Ctrl + Alt + Shift + S. | save it
(?:language|dark|theme|bigger|scale|size).*(?:editor|godot|interface)|(?:editor|godot|interface).*(?:language|theme|bigger|scale|size)|langue | Open Editor > Editor Settings, under Interface > Editor. Language, theme and size are there; it asks to start again. | open the editor settings
shortcuts?|raccourcis? | Open Editor > Editor Settings, the tab Shortcuts. Every key can be changed there. | open the editor settings
(?:help|documentation|manual|learn|docs|aide) | Press F1 and type what you want to know. It is Godot's whole handbook, also without internet. | open the help
(?:find|search).*(?:command|anything|menu) | Press Ctrl + Shift + P: the Command Palette finds any command by its name. | open the command palette
(?:find|search|replace).*(?:script|code|word|files) | Press Ctrl + F in the script, or Ctrl + Shift + F for all files of the project. |
(?:other|another|different|switch|close) .*project|project (?:list|manager)|autre projet | Choose Project > Quit to Project List. | quit to the project list
undo|go back(?: a step| one step)?$|annuler | Press Ctrl + Z. | undo
(?:more|bigger|hide) .*(?:space|room|view)|distraction | Press Ctrl + Shift + F11: only the view stays. The same keys bring the panels back. | turn on distraction free mode
(?:movie|video|film|record) .*|enregistrer une vid[ée]o | Click the film clapper beside the run buttons at the top right, then run the game: it is written to a video file. |
(?:move|turn|rotate|scale|resize|place) .*(?:node|object|it|sprite|thing|piece) | Click it, then press W to move, E to rotate or S to scale in the 2D view. In 3D scaling is R. | make it bigger
(?:add|create|make|new|insert|put|ajoute\w*|cr[ée]er?).*(?:nodes?|n[œo]e?uds?|objects?|things?|something|player|enemy|character) | Click the plus at the top of the Scene panel, or press Ctrl + A. Type what you need, for example Sprite2D, and press Create. | add a player
