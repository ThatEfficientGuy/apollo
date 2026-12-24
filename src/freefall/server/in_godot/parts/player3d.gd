extends CharacterBody3D
## Walks with the arrows or WASD, jumps with space.

@export var speed := 6.0
@export var jump := 6.0

var _start := Vector3.ZERO


func _ready() -> void:
	_start = position


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity += get_gravity() * delta
	elif Input.is_action_just_pressed("ui_accept"):
		velocity.y = jump
	var way := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
	way.x += float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A))
	way.y += float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W))
	way = way.limit_length()
	velocity.x = way.x * speed
	velocity.z = way.y * speed
	move_and_slide()
	if has_node("Look") and way != Vector2.ZERO:
		$Look.rotation.y = lerp_angle($Look.rotation.y, atan2(-way.x, -way.y), 12.0 * delta)
	if position.y < _start.y - 30:
		position = _start
		velocity = Vector3.ZERO
