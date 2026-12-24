extends Area3D
## Turns, and is collected by the player.

@export var points := 1


func _ready() -> void:
	body_entered.connect(_touched)


func _process(delta: float) -> void:
	rotate_y(delta * 3.0)


func _touched(body: Node) -> void:
	if body.is_in_group("player"):
		get_tree().call_group("score", "add", points)
		queue_free()
