extends CharacterBody3D
## Looks with the mouse, walks with WASD or the arrows, jumps with space.
## Escape gives the mouse back.

@export var speed := 6.0
@export var jump := 6.0
@export var mouse := 0.003


func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		rotate_y(-event.relative.x * mouse)
		$Camera.rotation.x = clampf($Camera.rotation.x - event.relative.y * mouse, -1.4, 1.4)
	elif event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	elif event is InputEventMouseButton:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity += get_gravity() * delta
	elif Input.is_action_just_pressed("ui_accept"):
		velocity.y = jump
	var way := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
	way.x += float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A))
	way.y += float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W))
	var to := transform.basis * Vector3(way.x, 0, way.y).limit_length() * speed
	velocity.x = to.x
	velocity.z = to.z
	move_and_slide()
