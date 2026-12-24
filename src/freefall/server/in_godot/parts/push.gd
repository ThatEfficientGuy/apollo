extends CharacterBody2D
## Like top_down, and pushes boxes.

@export var speed := 300.0
@export var strength := 80.0


func _physics_process(_delta: float) -> void:
	velocity = Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down") * speed
	move_and_slide()
	for i in get_slide_collision_count():
		var hit := get_slide_collision(i)
		if hit.get_collider() is RigidBody2D:
			hit.get_collider().apply_central_impulse(-hit.get_normal() * strength)
