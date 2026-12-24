extends CharacterBody2D
## Moves in all directions with the arrow keys, WASD or a gamepad.

@export var speed := 300.0


func _physics_process(_delta: float) -> void:
	var way := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
	way.x += float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A))
	way.y += float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W))
	velocity = way.limit_length() * speed
	move_and_slide()
