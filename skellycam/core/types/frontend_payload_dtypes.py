import numpy as np


class MessageType:
    PAYLOAD_HEADER = 0
    FRAME_HEADER = 1
    PAYLOAD_FOOTER = 2


FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE = np.dtype([
    ('message_type', '<u1'),
    ('frame_number', '<i8'),
    ('number_of_cameras', '<i4'),
], align=True)

FRONTEND_FRAME_HEADER_DTYPE = np.dtype([
    ('message_type', '<u1'),
    ('frame_number', '<i8'),
    ('camera_id', 'S16'),
    ('camera_index', '<i4'),
    ('image_width', '<i4'),
    ('image_height', '<i4'),
    ('color_channels', '<i4'),
    ('jpeg_string_length', '<i4'),
], align=True)
