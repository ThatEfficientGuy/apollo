extends Area2D
## A key. A door opens for the player who has one.


func _ready() -> void:
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if body.is_in_group("player"):
		body.set_meta("keys", int(body.get_meta("keys", 0)) + 1)
		queue_free()
