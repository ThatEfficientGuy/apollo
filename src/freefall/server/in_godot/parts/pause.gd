extends CanvasLayer
## Escape stops the game and shows the menu.


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	hide()
	%Go.pressed.connect(_turn)
	%Again.pressed.connect(_again)
	%Quit.pressed.connect(get_tree().quit)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"):
		_turn()


func _turn() -> void:
	visible = not visible
	get_tree().paused = visible
	if visible:
		%Go.grab_focus()


func _again() -> void:
	get_tree().paused = false
	get_tree().reload_current_scene()
