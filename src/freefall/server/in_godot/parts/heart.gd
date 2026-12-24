extends Area2D
## Gives the player one more life.


func _ready() -> void:
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if body.is_in_group("player"):
		get_tree().call_group("health", "gain", 1)
		queue_free()
