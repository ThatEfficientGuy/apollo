extends Area2D
## Hurts the player who touches it.

@export var harm := 1


func _ready() -> void:
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if not body.is_in_group("player"):
		return
	if get_tree().has_group("health"):
		get_tree().call_group("health", "lose", harm)
	else:
		get_tree().reload_current_scene.call_deferred()
