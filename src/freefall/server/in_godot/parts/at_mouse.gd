extends Node
## What it is under follows the mouse.

@export var speed := 8.0


func _process(delta: float) -> void:
	get_parent().global_position = get_parent().global_position.lerp(get_parent().get_global_mouse_position(), minf(1.0, speed * delta))
