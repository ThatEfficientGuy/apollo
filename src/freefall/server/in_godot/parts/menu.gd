extends Control
## Play starts the game, Quit ends it.

@export_file("*.tscn") var game := ""


func _ready() -> void:
	%Play.pressed.connect(_play)
	%Quit.pressed.connect(get_tree().quit)
	%Play.grab_focus()


func _play() -> void:
	if game == "":
		push_warning("Choose the scene to start: select the menu, then Game in the inspector.")
	else:
		get_tree().change_scene_to_file(game)
