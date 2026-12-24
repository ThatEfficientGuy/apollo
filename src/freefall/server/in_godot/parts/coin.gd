extends Area2D
## Floats, and is collected by the player.

@export var points := 1

var _time := randf() * 6.0


func _ready() -> void:
	body_entered.connect(_touched)


func _process(delta: float) -> void:
	_time += delta * 4.0
	if has_node("Picture"):
		$Picture.position.y = sin(_time) * 4.0


func _touched(body: Node) -> void:
	if body.is_in_group("player"):
		get_tree().call_group("score", "add", points)
		queue_free()
