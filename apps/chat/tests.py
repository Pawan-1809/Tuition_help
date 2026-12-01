from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase

from apps.accounts.models import User
from .consumers import ChatConsumer, InboxConsumer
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

    def test_unread_counts_follow_delivery_read_and_reconnect(self):
        parent = User.objects.create_user(email='reader@example.test')
        tutor = User.objects.create_user(email='teacher@example.test', role='tutor')
        thread = ChatThread.objects.create()
        thread.participants.add(parent, tutor)
        Message.objects.create(thread=thread, sender=parent, text='Earlier question')

        async def conversation():
            sockets = []

            async def connect(consumer, user):
                socket = WebsocketCommunicator(consumer.as_asgi(), '/ws/')
                socket.scope.update(user=user, url_route={'kwargs': {'thread_id': str(thread.pk)}})
                self.assertTrue((await socket.connect())[0])
                sockets.append(socket)
                return socket

            try:
                badges = [await connect(InboxConsumer, tutor) for _ in range(2)]
                for badge in badges:
                    self.assertEqual(await badge.receive_json_from(), {'unread': 1})
                sending = await connect(ChatConsumer, parent)
                receiving = await connect(ChatConsumer, tutor)
                await receiving.send_json_to({'resume_after': 0})
                earlier = await receiving.receive_json_from()
                self.assertEqual(earlier['message'], 'Earlier question')
                self.assertEqual(await receiving.receive_json_from(), {'type': 'chat.resumed'})
                await sending.send_json_to({'message': 'New question'})
                latest = await receiving.receive_json_from()
                for badge in badges:
                    self.assertEqual(await badge.receive_json_from(), {'unread': 2})
                await receiving.send_json_to({'read_through': earlier['id']})
                for badge in badges:
                    self.assertEqual(await badge.receive_json_from(), {'unread': 1})
                await receiving.send_json_to({'resume_after': earlier['id']})
                self.assertEqual((await receiving.receive_json_from())['id'], latest['id'])
                self.assertEqual(await receiving.receive_json_from(), {'type': 'chat.resumed'})
                await receiving.send_json_to({'read_through': latest['id']})
                for badge in badges:
                    self.assertEqual(await badge.receive_json_from(), {'unread': 0})
                reopened = await connect(InboxConsumer, tutor)
                self.assertEqual(await reopened.receive_json_from(), {'unread': 0})
            finally:
                for socket in sockets:
                    await socket.disconnect()

        async_to_sync(conversation)()
