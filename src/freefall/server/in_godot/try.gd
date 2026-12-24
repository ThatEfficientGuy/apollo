extends SceneTree
## Apollo's trial run, without a window: plays a copy of the scene for two
## seconds, presses the keys its scripts ask for, and shows the mistakes.

var _keys: Array = []
var _frame := 0


func _initialize() -> void:
	for word in OS.get_cmdline_user_args():
		_keys.append(OS.find_keycode_from_string(word))
	for action in ["ui_right", "ui_accept", "ui_up", "ui_left", "ui_down"]:
		_keys.append(action)
	change_scene_to_file("res://.godot/apollo/try.tscn")


func _process(_delta: float) -> bool:
	_frame += 1
	var i := _frame / 12
	if _frame % 12 == 1 and i < _keys.size():
		_press(_keys[i], true)
	elif _frame % 12 == 9 and i < _keys.size():
		_press(_keys[i], false)
	return _frame > maxi(120, _keys.size() * 12 + 40)


func _press(what: Variant, on: bool) -> void:
	var event: InputEvent
	if what is String:
		event = InputEventAction.new()
		event.action = what
	else:
		event = InputEventKey.new()
		event.keycode = what
		event.physical_keycode = what
	event.pressed = on
	Input.parse_input_event(event)
