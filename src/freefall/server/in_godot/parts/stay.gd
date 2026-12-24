extends Node
## Keeps what it is under on the screen.

@export var area := Vector2(1152, 648)
@export var edge := 30.0


func _physics_process(_delta: float) -> void:
	get_parent().position = get_parent().position.clamp(Vector2(edge, edge), area - Vector2(edge, edge))
