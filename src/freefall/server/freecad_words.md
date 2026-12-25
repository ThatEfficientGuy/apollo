# What the parts of FreeCAD's window and its words mean, for uimap.py.
# words (a regular expression) | panel, workbench or word | its name in FreeCAD | what it is: a word's is a sentence of its own, the others go on after the name
model(?: tree| panel| view)?|(?:the )?tree(?: view)?|(?:combo|tree) view|(?:list of )?(?:the )?(?:parts|steps)(?: list)?|arborescence|arbre | panel | Model | has everything your drawing is made of, step by step. A double-click on a step changes its sizes
propert(?:y|ies)(?: view| panel| editor)?|data (?:tab|panel)|(?:panneau )?propri[ée]t[ée]s | panel | Property View | has the numbers of what you clicked: its sizes and place under Data, its color under View
tasks?(?: panel| view| tab)?|t[âa]ches | panel | Tasks | has the settings of the command you are using now, with OK and Cancel. It comes up by itself
report(?: view| panel)?|messages?(?: panel| window)?|rapport | panel | Report View | shows what FreeCAD has to say: warnings, and why something failed
python(?: console)?|console | panel | Python Console | is for people who write programs: every command can be typed here
selection(?: view| panel)? | panel | Selection View | lists what is clicked now, down to single edges
part ?design(?: workbench)?|atelier part ?design | workbench | Part Design | builds one solid part step by step, from sketches: pads add material, pockets cut it away. It is the best start for 3D printing
sketcher(?: workbench)?|(?:atelier )?esquisseur|atelier esquisse | workbench | Sketcher | makes flat drawings with exact sizes. They are what Part Design makes solid
part (?:workbench|atelier)|part|atelier part | workbench | Part | puts finished shapes such as boxes and cylinders together: joined, cut out of each other, or pulled up from a sketch
draft(?: workbench)? | workbench | Draft | is for flat drawing in 2D: lines, circles, text and copies in rows or rings
assembly(?: workbench)?|assemblage | workbench | Assembly | puts several parts together with joints, so that they can turn and slide
tech ?draw(?: workbench)?|(?:the )?(?:technical )?drawings? (?:page|workbench)|technical drawings?|dessin technique | workbench | TechDraw | makes a page on paper from your part, with its views and dimensions
fem(?: workbench)?|simulation(?: workbench)? | workbench | FEM | puts a force on a part and shows where it bends or breaks
cam(?: workbench)?|path workbench | workbench | CAM | turns a part into the paths of a milling machine
bim(?: workbench)?|arch(?:itecture)?(?: workbench)? | workbench | BIM | is for buildings: walls, windows, floors and stairs
mesh(?: workbench)? | workbench | Mesh | is for models made of triangles, such as STL files: it looks at them, repairs and cuts them
spreadsheet(?: workbench)?|tableur | workbench | Spreadsheet | is a table of numbers. A size in your part can take its value from a cell
surface(?: workbench)? | workbench | Surface | makes curved skins between edges, such as a car body
material(?: workbench)?|mat[ée]riau | workbench | Material | says what a part is made of, such as steel or plastic, and how it looks
open ?scad(?: workbench)? | workbench | OpenSCAD | is for models written as text in OpenSCAD
reverse engineering(?: workbench)? | workbench | Reverse Engineering | makes a clean shape from a scan
points(?: workbench)? | workbench | Points | is for clouds of points from a scanner
robot(?: workbench)? | workbench | Robot | plays the movements of a robot arm
inspection(?: workbench)? | workbench | Inspection | compares a real, measured part with its drawing
workbench(?:es)?|ateliers? | word | Workbench | A workbench is a set of tools for one kind of work. Changing it changes the menus and the buttons, your drawing stays. The list is at the top, and in View > Workbench.
constraints?|contraintes? | word | Constraint | A constraint is a rule in a sketch: this line is 20 mm, these two are equal, this one is upright. When everything has its rule, the sketch turns green.
bod(?:y|ies)|corps | word | Body | A body holds one single part and all its steps: sketches, pads, pockets.
sketch(?:es)?|esquisse | word | Sketch | A sketch is a flat drawing with exact sizes. A pad makes it solid, a pocket cuts it out.
(?:step|stp)(?: files?| format)? | word | STEP | A STEP file holds an exact shape that nearly every CAD program can open and change. In your part, a step is one line in the tree, such as a pad or a hole.
features?|steps | word | Feature | A feature is one step of your part, such as a pad, a hole or a fillet. Change an early one, and all later ones follow.
mesh(?:es)? | word | Mesh | A mesh is a shape made of many small triangles, like an STL file. It has no steps that can be changed.
solids? | word | Solid | A solid is a closed shape with an inside. Only a solid can be printed.
(?:the )?origin|origine | word | Origin | The origin is the point 0, 0, 0 of your drawing, with its three planes. Sketches usually start on one of them.
external geometry | word | External Geometry | External geometry is an edge of your part that you bring into a sketch, to hang your drawing on it.
degrees? of freedom|dof | word | Degrees of Freedom | The degrees of freedom are what can still move in a sketch. At zero, every line has its place.
navigation(?: style)? | word | Navigation Style | The navigation style is how the mouse turns the view. It can be changed at the bottom right.
macros? | word | Macro | A macro is a row of commands that is recorded once and played again as often as you like, in the menu Macro.
(?:the )?(?:weld|union|fuse|join|boolean union|weld or join|join or weld)(?: tool| button| command)? | menu | Union | melts the parts you clicked into one
(?:the )?(?:measur(?:e|ing)|ruler|(?:outil de )?mesure|m[èe]tre)(?: tool| button| command)? | menu | Measure | tells the length, angle or distance of what you click
(?:the )?(?:preferences|settings|options)|(?:freecad |freecad's |program )(?:settings|preferences|options)|pr[ée]f[ée]rences|param[èe]tres | menu | Preferences | sets how FreeCAD itself looks and works
(?:the )?(?:standard |side |ready )?views?(?: buttons?)? | word | Standard Views | The standard views show the part from its sides. It is in View > Standard Views. The keys 1 to 6 do the same, and 0 shows the corner.
(?:the )?(?:clipping|cutting|section) (?:plane|view)|clipping | menu | Clipping View | cuts the picture open, so that you see inside. Your part stays whole
(?:the )?(?:tool ?bars?|tools at the top|icons at the top)(?: icons)? | word | Toolbars | The toolbars are the rows of buttons at the top. Every workbench has its own. The list is in View > Toolbars.
fully constrained|(?:a )?green sketch|full(?:y)? defined | word | Fully constrained | Fully constrained means that every line of the sketch has its size and place: nothing can slip. The sketch turns green then.
expressions? | word | Expression | An expression is a formula instead of a number, such as a cell of a spreadsheet, or another size times two. It is in the field of any size: type = there.
stl(?: files?)? | word | STL | An STL file is a shape made of triangles. Slicers for 3D printers read it, but its steps are gone.
draft angle|draft tool | menu | Draft | leans the sides of a part a little, so that it comes out of a mold
(?:a |the )?(?:datum|work|reference) planes?|datums? | word | Datum Plane | A datum plane is a help plane that you put anywhere, to start a sketch on it. Its button is in the toolbar of Part Design.
key ctrl z | word | Ctrl + Z | Ctrl + Z takes the last step back.
key delete | word | Delete | Delete removes what you clicked. Ctrl + Z brings it back.
key space | word | Space | The space bar hides what you clicked, and shows it again.
revolutions?(?: tool)?|r[ée]volution | menu | Revolve | turns a sketch around a line and makes it solid, such as a vase or a wheel
shell(?: tool)?|hollow(?: tool)? | menu | Thickness | makes a solid hollow: the side you click opens, and a wall stays
(?:the )?grid(?: lines)? | word | Grid | The grid is the net of lines in a sketch, to place points evenly. It is in Edit > Preferences, Sketcher, the page Grid.
key w | word | W | W begins the keys of the workbenches: press W, then a number. W then 8 is Part Design.
key v | word | V | V begins the keys of the view: V then F shows all of it.
(?:the )?units?(?: system)?|unit[ée]s? | word | Units | The units say if a number is in millimeters or inches. It is in Edit > Preferences, the page General: Default unit system.
parametric|param[ée]trique | word | Parametric | Parametric means that your part remembers how it was made. Change one number, and everything after it follows.
key 0 | word | 0 | 0 shows the part from the corner.
