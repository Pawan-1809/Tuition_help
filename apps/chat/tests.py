from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase

from apps.accounts.models import User
from .consumers import ChatConsumer
from .models import ChatThread, Message


class ChatDeliveryTests(TransactionTestCase):
    def test_room_members_can_exchange_messages(self):
        parent = User.objects.create_user(email='parent@example.test')
        tutor = User.objects.create_user(email='tutor@example.test', role='tutor')
        thread = ChatThread.objects.create()
        thread.participants.add(parent, tutor)

        async def exchange():
            sockets = []
            for user in (parent, tutor):
                socket = WebsocketCommunicator(ChatConsumer.as_asgi(), '/ws/chat/')
                socket.scope.update(user=user, url_route={'kwargs': {'thread_id': str(thread.pk)}})
                connected, _ = await socket.connect()
                self.assertTrue(connected)
                sockets.append(socket)
            try:
                await sockets[0].send_json_to({'message': 'Is the maths class available?'})
                for socket in sockets:
                    event = await socket.receive_json_from()
                    self.assertEqual(event['sender_id'], parent.pk)
                    self.assertEqual(event['message'], 'Is the maths class available?')
            finally:
                for socket in sockets:
                    await socket.disconnect()

        async_to_sync(exchange)()
        self.assertEqual(Message.objects.filter(thread=thread).count(), 1)
