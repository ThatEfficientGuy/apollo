# How things are done in FreeCAD 1.1, for “how do I …” (freecad.py, helped).
# words in the question (a regular expression) | the way | what Apollo does when he is told so
# The first line that fits is told. Every “Menu > Command” here is looked up in the real FreeCAD by a test, and every
# sentence in the last column is one that Apollo understands.
(?:see|look at|show) .*(?:back|left|right|front|bottom|underneath|behind|other side)|vue (?:de |arri[èe]re) | Press 1 for the front, 2 top, 3 right, 4 back, 5 bottom, 6 left, and 0 for the corner. | show it from the back
refresh|recompute|(?:update|recalculate) (?:the |my )?(?:drawing|part|model|it) | Choose Edit > Recompute, or press F5. |
rename|(?:another|new) name|name of (?:the |a |my )?(?:part|body|sketch) | Click it in the tree on the left, press F2, and type the new name. | rename it to lid
(?:make|makes|turn|turns|get) (?:it|this|the sketch|a sketch|them) (?:(?:in)?to )?(?:a )?solid | Close the sketch, leave it selected, and choose Part Design > Additive Features > Pad. Give the height. | pad it 10 mm
(?:picture|image|screenshot|photo) of | Choose Tools > Save Image, and give it a size and a name. |
(?:draw|make|add) (?:a |an |some |two )?(?:circles?|cercle)\b(?!.*(?:same|equal)) | In an open sketch choose Sketch > Geometries > Circle From Center. Click the middle, then the edge. | draw a circle 20 wide
(?:make|turn|paint|color) (?:it|this|the part|that) (?:red|green|blue|yellow|black|white|gr[ae]y|orange|pink|purple|brown) | Click the part, then View > Appearance. | make it blue
show (?:everything|all of it|the whole)|see (?:everything|all of it|the whole) | Press V then F: the whole part fits in the view. | fit everything on the screen
background | Choose Edit > Preferences, Display, the page Colors: Background Color is there. | open the preferences
(?:new|empty|blank) (?:project|document|file|drawing)|start (?:from (?:zero|scratch|nothing)|over)|nouveau (?:document|projet) | Choose File > New Document, or press Ctrl + N. Then Part Design > New Body, and a sketch in it, is the usual start. | make a new drawing
(?:open|load|import)(?!.*\b(?:change|edit|modify|solid)\b).*(?:step|stp|stl|3mf|files?)|ouvrir .*fichier | Choose File > Open, or press Ctrl + O, and pick the file. To put it into the drawing that is open, take File > Import. |
(?:scale|resize) (?:a |the |my |it|this)|same shape but (?:bigger|smaller) | Choose Part > Scale in the Part workbench, and give the factor: 2 is twice as big. | go to the part workbench
(?:select|pick|choose) (?:an? |the |several |more |two )*(?:edges?|faces?|sides?|corners?) | Click it in the view: it turns green. Hold Ctrl for more than one. |
(?:see|find|know|get|read) .*(?:volume|weight|mass|how heavy) | Ask me: “how heavy is it”. By hand, choose Tools > Measure and click the part. | how heavy is it
\bcolou?r\b | Click the part, then View > Appearance. | make it blue
(?:change|set|switch|choose).*\blanguage\b|\blanguage of (?:freecad|the (?:program|menus?))|langue | Choose Edit > Preferences, the page General: Language is there. FreeCAD changes at once. | open the preferences
dark (?:mode|theme)|light (?:mode|theme)|\bthemes?\b|th[èe]me|mode sombre | Choose Edit > Preferences, the page General: Theme is there, light or dark. | open the preferences
(?:inch(?:es)?|units?|centimet\w+|pouces?|unit[ée]s?)\b | Choose Edit > Preferences, the page General: change Default unit system there. | open the preferences
mouse .*(?:like|style|works?|turns?|setting)|navigation style | Choose Edit > Preferences, Display, the page Navigation: 3D navigation says how the mouse turns the view. The style is also at the bottom right of the window. |
add-?ons?|plug-?ins?|extensions? | Choose Tools > Addon Manager, pick one and press Install. FreeCAD wants to start again afterwards. | open the addon manager
spreadsheet|table of (?:sizes|numbers)|tableur | Choose View > Workbench > Spreadsheet and make a new sheet. Right-click a cell, choose Properties and give it an Alias. In the field of a size write = and then Spreadsheet, a dot and that name. | go to the spreadsheet workbench
(?:dimensions?|sizes?|measures?) (?:on|in|to|onto) (?:a |the |my )?(?:drawing|page|paper|plan) | Choose View > Workbench > TechDraw: make a page there, put a view of the part on it, then add its dimensions from the menu TechDraw. | go to techdraw
(?:parts?|pieces) .*(?:that )?(?:moves?|turns?|slides?|joints?|hinge)|(?:hinge|joint)s? | Choose View > Workbench > Assembly, make a new assembly there, insert the parts and join them with a joint. | go to the assembly workbench
(?:see|look) inside|cut (?:it |the part )?in half to|cross[- ]?section|section view|clip(?:ping)? | Choose View > Clipping View: it cuts the picture open, and your part stays whole. | open the clipping view
(?:rotate|turn|spin|move|orbit) (?:the |my )?(?:view|camera)|tourner la vue | Hold the middle mouse button, press the right one too, and move the mouse. The wheel zooms. Or press 1 to 6 for the sides and 0 for the corner. | show it from the top
macros?\b.*|(?:record|repeat) .*(?:steps|commands) | Choose Macro > Record Macro, do your steps, and stop it in the same menu. Macro > Macros plays them again. |
tech(?:nical)? ?draw|on paper|blueprint|plan (?:for|to) print|(?:drawing|sheet) with dimensions|dessin technique | Choose View > Workbench > TechDraw: there a page is made of the part, with its views and dimensions. |
strong|strength|stress|break|bend|simulat|r[ée]sistance | Choose View > Workbench > FEM: there a force is put on the part and it shows where it bends. It takes some time to learn. |
assembl | Choose View > Workbench > Assembly, make a new assembly there, insert the parts and join them. |
(?:go |get |switch |change )(?:back )?(?:in)?to (?:the )?(?:part ?design|sketcher|part|draft|mesh|assembly|another workbench|other workbench)|(?:change|switch|find) (?:the )?workbench | Choose it in View > Workbench, or in the list at the top. Part Design has the keys W then 8. |
hexagon|octagon|pentagon|triangle|polygon | In the open sketch choose Sketch > Geometries > Polygon, or the shape itself there, click the middle and then a corner. | make a hexagon 20 wide and 10 high
tool ?bars?|panel (?:back|is gone|disappeared)|tree (?:back|is gone|disappeared) | Right-click an empty place in the toolbar at the top: a list of all toolbars and panels opens, and a click brings one back. |
difference between (?:a )?pads? and (?:a )?pockets?|difference between (?:a )?pockets? and (?:a )?pads? | Both take a sketch and give it depth. A pad adds material, a pocket cuts it away. | pad it 10 mm
difference between (?:a )?fillets? and | A fillet makes an edge round, a chamfer cuts it off at an angle. |
difference between (?:the )?part (?:workbench )?and|difference between (?:the )?part design and | Part Design builds one part step by step from sketches, in a body. Part puts together finished shapes like boxes and cylinders. For something to print, Part Design is the usual one. |
difference between (?:a )?bod(?:y|ies) and | A body holds one single part and all its steps: sketches, pads, pockets. A part is a box that can hold several bodies. |
thread|filetage|tap a hole | Put a circle where the hole goes, close the sketch, and choose Part Design > Subtractive Features > Hole. Take a Standard such as ISO metric there: then its thread can be chosen. |
screw|bolt|\bvis\b | Draw a circle where the screw goes, close the sketch, and choose Part Design > Subtractive Features > Hole. Choose the Standard there, and FreeCAD knows the size. | drill a 4 mm hole in the middle
(?:repeat|copy|pattern|array|several|multiple).*(?:circle|round|around|circular)|polar pattern|en cercle | Click the step to repeat in the tree on the left, for example the pocket, then Part Design > Transformation Features > Polar Pattern. Give the axis and the number of occurrences. |
(?:repeat|pattern|array|in a row|in a line|linear)|r[ée]p[ée]te | Click the step to repeat in the tree on the left, then Part Design > Transformation Features > Linear Pattern. Give the direction, the length and the number of occurrences. | copy it 3 times
mirror|symm?etr(?:y|ical) (?:part|body|shape)|miroir | Click the step in the tree on the left, then Part Design > Transformation Features > Mirror, and choose the plane. |
hollow|\bshell\b|thin walls?|empty inside|creu[xs]|[ée]vide | Click the side that should be open, then Part Design > Dress-Up Features > Thickness, and give the wall. | make it hollow with 2 mm walls
chamfer|bevel|chanfrein | Click the edges with Ctrl held, then Part Design > Dress-Up Features > Chamfer, and give the size. | chamfer the edges 1 mm
fillet|round(?:ed)? (?:the |an? |my |its |some )?(?:edges?|corners?)|(?:edges?|corners?) (?:be |more |to be )?(?:round|smooth)|cong[ée]|arrondi | Click the edges with Ctrl held, then Part Design > Dress-Up Features > Fillet, and give the radius. | round the edges by 2 mm
slot|rainure | In an open sketch choose Sketch > Geometries > Slot, click its two ends and then its width. Close the sketch and cut it with Part Design > Subtractive Features > Pocket. | cut a slot 20 by 5 through it
\btext\b|letters?|writing|engrav|my name|texte|graver | Choose Drafting > Shape From Text in the Draft workbench: type the text and choose a font file. Then Part > Extrude gives it a height. |
construction (?:line|geometry|mode)|help(?:er)? line | Select the line in the open sketch and choose Sketch > Geometries > Toggle Construction Geometry. It stays as a help line and is not padded. | toggle construction
(?:not|isn't|is not|n't) closed|open sketch|find (?:the |a )?gaps?|pas ferm[ée] | Choose Sketch > Validate Sketch and press Find there: it marks the ends that do not meet. | what is wrong with the sketch
same (?:length|size|radius)|equal(?!ly)|m[êe]me (?:longueur|taille) | Click both lines in the open sketch, then Sketch > Constraints > Equal Constraint, or press E. | add an equal constraint
(?:two |2 |both )?(?:points?|ends?|corners?|lines?) (?:together|meet|touch|connect)|connect (?:two |the |both )?(?:points?|ends?|lines?)|coincident | Click both points in the open sketch, then Sketch > Constraints > Coincident Constraint, or press C. | add a coincident constraint
parallel|parall[èe]le | Click both lines in the open sketch, then Sketch > Constraints > Parallel Constraint, or press P. | add a parallel constraint
perpendicular|right angle|90 degrees|perpendiculaire|angle droit | Click both lines in the open sketch, then Sketch > Constraints > Perpendicular Constraint, or press N. | add a perpendicular constraint
(?:straight|horizontal|vertical).*(?:line|constraint)|(?:line|constraint).*(?:straight|horizontal|vertical) | Click the line in the open sketch and press A: it becomes horizontal or vertical, what is nearer. | add a horizontal constraint
symm?etri | Click the two points and then the line between them, then Sketch > Constraints > Symmetric Constraint, or press S. | add a symmetric constraint
(?:delete|remove|get rid of) (?:a |the |this |that |my )?constraints? | Click the constraint in the drawing or in the list on the left, and press Delete. |
(?:external|edge|line) (?:of|from) (?:the |another |an existing )?(?:part|body|face)|external (?:geometry|edge)|use an existing edge | In the open sketch choose Sketch > Sketcher Tools > External Projection and click the edge: you can hang your drawing on it. |
trim|cut (?:off )?(?:a |the )?line | In the open sketch choose Sketch > Sketcher Tools > Trim Edge, or press G then T, and click the piece that has to go. | use the trim tool
(?:set|give|change|add|enter|put).*(?:dimensions?|length|size|measure).*(?:line|circle|sketch)|(?:dimension|size) (?:in|to|on) (?:the |a |my )?(?:sketch|line|circle)|exact (?:size|length) | Click the line or circle in the open sketch and press D, then type the number. | use the dimension tool
(?:leave|close|exit|finish|quit|get out of) (?:the |this |my |a )?sketch|quitter l'esquisse | Choose Sketch > Leave Sketch, or press Close in the panel on the left. | close the sketch
(?:sketch|draw(?:ing)?|dessiner|esquisse) (?:something |a sketch |a circle |a shape )?(?:on|onto|on top|sur) .*(?:face|side|top|box|part|body|it|dessus|surface)|(?:sketch|draw) on | Click the flat side of the part, then Sketch > New Sketch. | make a sketch on top of it
(?:move|attach|put) (?:the |my |a )?sketch|sketch to another | Click the sketch in the tree, then Sketch > Attach Sketch, and choose the new side. |
(?:join|combine|fuse|merge|unite|glue|weld|put).*(?:parts?|bod(?:y|ies)|objects?|shapes?|pieces|things|together)|union|assembler | Click both parts with Ctrl held, then Part > Boolean > Union in the Part workbench. | join them
(?:cut|subtract|remove) (?:one |an? |the |my )?(?:part|body|object|shape|box|cylinder).*(?:from|out of|with|by) | Click the part that stays, then with Ctrl the one that cuts, then Part > Boolean > Cut in the Part workbench. | cut the cylinder out of the box
(?:open|import|edit|change) (?:an? |the )?(?:stl|mesh|3mf) | Choose File > Import. It comes in as a mesh: Part > Shape From Mesh, then Part > Convert to Solid, makes a part of it that can be changed. |
3 ?d[ -]?print|print(?:er|ing)?|\bstl\b|\b3mf\b|slicer|imprim | Click the part and choose File > Export. Take STL or 3MF as the type: that is what a slicer opens. | export it for printing
revolve|vase|lathe|bottle|bowl|spin (?:it|a|the)|turn (?:a |the |my )?(?:sketch|drawing|profile|shape|outline)|r[ée]volution | Draw half of its outline beside the vertical axis, close the sketch, then Part Design > Additive Features > Revolve, and choose the axis. |
loft|from one shape (?:in)?to another|between two (?:sketches|shapes) | Draw two sketches at different heights. Click the first one, then Part Design > Additive Features > Additive Loft, and add the second one as a section. |
sweep|along (?:a |the )?(?:path|line|curve)|bent (?:pipe|tube)|additive pipe | Make two sketches: the profile and the path. Click the profile, then Part Design > Additive Features > Additive Pipe, and choose the path. |
spring|helix|ressort | Draw the wire's round section beside the vertical axis, then Part Design > Additive Features > Additive Helix. Give the pitch and the height. |
\bgears?\b|engrenage | Choose Part Design > Involute Gear, give the number of teeth, and pad it. | make a gear 40 wide and 8 thick
colou?r|couleur | Click the part, then View > Appearance. | make it blue
transparent|see through | Click the part, then View > Toggle Transparency. | make it transparent
measure|(?:distance|angle) between|how long .*is|mesurer | Choose Tools > Measure and click what you want to measure. | how big is it
(?:turn|rotate|move|spin|look around|orbit).*(?:view|camera)|see (?:it |the part )?from|look at it from|zoom|tourner la vue | Press 1 to 6 for the sides, 0 for the corner view, and V then F to see all of it. The mouse wheel zooms. | show it from the top
(?:rotate|turn|tilt) (?:the |my |a )?(?:part|box|body|it|object) | Click the part, then Edit > Transform, and pull the round arrows. | rotate it 90 degrees
(?:move|shift|drag) (?:the |my |a )?(?:part|box|body|it|object|piece)|d[ée]placer | Click the part, then Edit > Transform, and pull the arrows. | move it 10 mm to the left
(?!.*\b(?:screen|display|paper)\b)(?:change|edit|modify|make).*(?:height|size|thick|bigger|higher|taller|longer|wider|dimension)|changer la (?:taille|hauteur) | Double-click the pad or the sketch in the tree on the left and give another number. | make it 3 higher
(?:hide|show) (?:the |a |my )?\w+|visibility|cacher | Click it in the tree on the left and press the space bar. | hide the sketch
undo|go back(?: a step| one step)?$|take .* back|annuler | Press Ctrl + Z. | undo
(?:delete|remove) (?:the |a |my |this )?(?:pad|pocket|sketch|step|part|body|fillet)|supprimer | Click it in the tree on the left and press Delete. | delete the last pocket
save|enregistrer | Press Ctrl + S. | save it as bracket
pocket|cut (?:a |the |an )?(?:hole|shape|something|into)|cut out|make (?:a |the )?holes?|holes?|trous?|poche | Click the flat side, then Sketch > New Sketch. Draw the shape, close the sketch, and choose Part Design > Subtractive Features > Pocket. | pocket it 3 mm deep
\bpads?\b|extru|pull .*up|give .*(?:height|depth)|protrusion | Close the sketch, leave it selected, and choose Part Design > Additive Features > Pad. Give the height. | pad it 10 mm
(?:new |make (?:a |the )?|create (?:a )?|start (?:a )?|draw (?:a )?|faire une )(?:sketch|esquisse) | Choose Sketch > New Sketch and pick a plane, or click a flat side of a part first. | make a new sketch
(?:start|begin|first|new part|make (?:a |my )?(?:box|cube|part|something|model|plate|cylinder|shape))|commencer | Choose Sketch > New Sketch, draw the outline, close it, and give it a height with Part Design > Additive Features > Pad. | make a box 40 by 30 by 10
