extends Area2D
## Up and down climb it.

@export var speed := 220.0


func _physics_process(_delta: float) -> void:
	for body in get_overlapping_bodies():
		if body is CharacterBody2D and body.is_in_group("player"):
			var way := Input.get_axis("ui_up", "ui_down")
			body.velocity.y = way * speed
