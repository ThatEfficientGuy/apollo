extends CanvasLayer
## When no life is left: "Game over", and a button to play again.


func _ready() -> void:
	hide()
	process_mode = Node.PROCESS_MODE_ALWAYS
	%Again.pressed.connect(_again)
	for lives in get_tree().get_nodes_in_group("health"):
		if "at_the_end" in lives:
			lives.at_the_end = false
		if lives.has_signal("empty"):
			lives.empty.connect(_over)


func _over() -> void:
	show()
	get_tree().paused = true
	%Again.grab_focus()


func _again() -> void:
	get_tree().paused = false
	get_tree().reload_current_scene()
