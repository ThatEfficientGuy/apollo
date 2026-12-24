extends Node
## Turns what it is under towards the mouse.


func _process(_delta: float) -> void:
	get_parent().look_at(get_parent().get_global_mouse_position())
