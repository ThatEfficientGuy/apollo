extends Node
## Who leaves the screen on one side comes back on the other.

@export var area := Vector2(1152, 648)


func _physics_process(_delta: float) -> void:
	get_parent().position = get_parent().position.posmodv(area)
