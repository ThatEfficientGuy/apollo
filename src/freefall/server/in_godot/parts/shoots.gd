extends Node2D
## Put it under an enemy: it shoots at the player.

@export var each := 1.5  # seconds
@export var bullet_speed := 300.0
@export var far := 700.0

var _rest := 1.0


func _process(delta: float) -> void:
	_rest -= delta
	var player := get_tree().get_first_node_in_group("player") as Node2D
	if _rest > 0 or player == null or player.global_position.distance_to(global_position) > far:
		return
	_rest = each
	var bullet := Bullet.new()
	bullet.velocity = (player.global_position - global_position).normalized() * bullet_speed
	bullet.position = global_position
	get_tree().current_scene.add_child(bullet)


class Bullet:
	extends Area2D
	var velocity := Vector2.ZERO
	var _time := 0.0

	func _ready() -> void:
		var hit := CollisionShape2D.new()
		hit.shape = CircleShape2D.new()
		hit.shape.radius = 7
		add_child(hit)
		body_entered.connect(_hit)

	func _draw() -> void:
		draw_circle(Vector2.ZERO, 7, Color.ORANGE_RED)

	func _physics_process(delta: float) -> void:
		position += velocity * delta
		_time += delta
		if _time > 5:
			queue_free()

	func _hit(body: Node) -> void:
		if body.is_in_group("enemy"):
			return
		if body.is_in_group("player"):
			if get_tree().has_group("health"):
				get_tree().call_group("health", "lose", 1)
			else:
				get_tree().reload_current_scene.call_deferred()
		queue_free()
