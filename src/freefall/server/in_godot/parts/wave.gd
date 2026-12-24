extends Node2D
## Aliens come from above, faster and faster.

@export var each := 1.2  # seconds
@export var speed := 120.0
@export var area := Vector2(1152, 648)  # the size of the field

var _time := 0.0
var _picture: Texture2D


func _ready() -> void:
	_picture = $Picture.texture
	$Picture.hide()


func _process(delta: float) -> void:
	_time -= delta
	if _time <= 0:
		_time = each
		each = maxf(each * 0.985, 0.35)
		speed += 2
		_alien()


func _alien() -> void:
	var alien := Alien.new()
	alien.speed = speed
	alien.position = Vector2(randf_range(60, area.x - 60), -40)
	var look := Sprite2D.new()
	look.texture = _picture
	alien.add_child(look)
	var hit := CollisionShape2D.new()
	hit.shape = CircleShape2D.new()
	hit.shape.radius = 24
	alien.add_child(hit)
	alien.add_to_group("enemy")
	add_child(alien)


class Alien:
	extends Area2D
	var speed := 120.0
	var _time := randf() * 6

	func _ready() -> void:
		body_entered.connect(_touched)

	func _physics_process(delta: float) -> void:
		_time += delta
		position += Vector2(sin(_time * 2) * 80, speed) * delta
		if position.y > 800:
			queue_free()

	func _touched(body: Node) -> void:
		if body.is_in_group("player"):
			get_tree().call_group("health", "lose", 1)
			queue_free()
