import json
 
class ENVOI_TYPE:
    TEXT = "ENVOI_TEXT"
    IMAGE = "ENVOI_IMAGE"
    AUDIO = "ENVOI_AUDIO"
    VIDEO = "ENVOI_VIDEO"
    SENSOR = "ENVOI_SENSOR"
    CLIENT_LIST = "ENVOI_CLIENT_LIST"
 
class RECEPTION_TYPE:
    TEXT = "RECEPTION_TEXT"
    IMAGE = "RECEPTION_IMAGE"
    AUDIO = "RECEPTION_AUDIO"
    VIDEO = "RECEPTION_VIDEO"
    SENSOR = "RECEPTION_SENSOR"
    CLIENT_LIST = "RECEPTION_CLIENT_LIST"
 
class ADMIN_TYPE:
    ROUTING_LOG = "ADMIN_ROUTING_LOG"
    CLIENT_CONNECTED = "ADMIN_CLIENT_CONNECTED"
    CLIENT_DISCONNECTED = "ADMIN_CLIENT_DISCONNECTED"
    CLIENT_LIST_FULL = "ADMIN_CLIENT_LIST_FULL"
 
class SensorId:
    LIGHT = "LIGHT"
    LED = "LED"
    BUTTON = "BUTTON"
    JOYSTICK = "JOYSTICK"
    TEMPERATURE = "TEMPERATURE"
    RFID = "RFID"
    ACCELEROMETER = "ACCELEROMETER"
 
class MessageType:
    DECLARATION = "DECLARATION"
    ENVOI = ENVOI_TYPE
    RECEPTION = RECEPTION_TYPE
    WARNING = "WARNING"
    SYS_MESSAGE = "SYS_MESSAGE"
    ADMIN = ADMIN_TYPE
 
 
class Message:
    def __init__(self, message_type: MessageType, value, emitter, receiver=None,sensor_id=None):
        self.message_type = message_type
        self.value = value
        self.emitter = emitter
        self.receiver = receiver
        self.sensor_id = sensor_id
 
    @staticmethod
    def default_message():
        return Message(MessageType.DECLARATION, "System", "This is a default message", "All")
 
    @staticmethod
    def from_json(json_data):
        data = json.loads(json_data)
        message_type = data['message_type']
        payload = data.get('data', {})
        emitter = payload.get('emitter', None)
        receiver = payload.get('receiver', None)
        sensor_id = payload.get('sensor_id', None)
        if sensor_id is None:
            sensor_id = payload.get('sensorId', None)
        if sensor_id is None:
            sensor_id = data.get('sensor_id', None)
        if sensor_id is None:
            sensor_id = data.get('sensorId', None)
        value = payload.get('value', None)
        return Message(message_type, value, emitter, receiver, sensor_id)
 
    def to_json(self):
        value = self.value
        if value is not None and not isinstance(value, str):
            try:
                value = json.dumps(value)
            except Exception:
                value = str(value)
        data = {
            'message_type': self.message_type,
            'data': {
                'emitter': self.emitter,
                'receiver': self.receiver,
                'value': value
            }
        }
        if self.sensor_id is not None:
            data['data']['sensor_id'] = self.sensor_id
            data['data']['sensorId'] = self.sensor_id
 
        return json.dumps(data)
 
message = Message(MessageType.DECLARATION, emitter="System", receiver="All", value="This is a test message")
messageRebuild = Message.from_json(message.to_json())
