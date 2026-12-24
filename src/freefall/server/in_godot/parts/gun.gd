extends Node2D
## Put it under the player: shoots at the mouse with a click or space, or with
## a key of its own to where the player looks.

@export var bullet_speed := 800.0
@export var each := 0.2  # seconds between two shots
@export var straight_up := false  # for a spaceship
@export var key: Key = KEY_NONE  # with a key it shoots ahead, not at the mouse

var _rest := 0.0


func _process(delta: float) -> void:
	_rest -= delta
	if _rest <= 0 and (Input.is_physical_key_pressed(key) if key != KEY_NONE else Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT) or Input.is_action_pressed("ui_accept")):
		_rest = each
		_shoot()


func _shoot() -> void:
	var bullet := Bullet.new()
	var way := Vector2.UP if straight_up else (get_global_mouse_position() - global_position).normalized()
	if key != KEY_NONE and not straight_up:
		var picture := get_parent().get_node_or_null("Picture")
		way = Vector2.LEFT if picture != null and "flip_h" in picture and picture.flip_h else Vector2.RIGHT
	bullet.velocity = way * bullet_speed
	bullet.position = global_position + way * 30
	bullet.add_to_group("shot")
	get_tree().current_scene.add_child(bullet)


class Bullet:
	extends Area2D
	var velocity := Vector2.ZERO
	var _time := 0.0

	func _ready() -> void:
		var hit := CollisionShape2D.new()
		hit.shape = CircleShape2D.new()
		hit.shape.radius = 6
		add_child(hit)
		body_entered.connect(_hit)
		area_entered.connect(_hit)

	func _draw() -> void:
		draw_circle(Vector2.ZERO, 6, Color.GOLD)

	func _physics_process(delta: float) -> void:
		position += velocity * delta
		_time += delta
		if _time > 3:
			queue_free()

	func _hit(what: Node) -> void:
		if what.is_in_group("player"):
			return
		if what.is_in_group("enemy"):
			get_tree().call_group("score", "add", 1)
			what.queue_free()
		if what is PhysicsBody2D or what.is_in_group("enemy"):
			queue_free()
