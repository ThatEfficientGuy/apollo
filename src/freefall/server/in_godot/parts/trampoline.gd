extends Area2D
## Throws up who comes on it.

@export var power := 1000.0


func _ready() -> void:
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if body is CharacterBody2D:
		body.velocity.y = -power
	elif body is RigidBody2D:
		body.linear_velocity.y = -power
	var look := create_tween()
	look.tween_property($Picture, "scale:y", 0.4, 0.05)
	look.tween_property($Picture, "scale:y", 1.0, 0.2)
