import json
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.db import transaction
from django.utils import timezone

from .models import ChatThread, Message


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.thread_id = self.scope['url_route']['kwargs']['thread_id']
        self.group = f'chat_{self.thread_id}'
        user = self.scope['user']
        if not user.is_authenticated or not await ChatThread.objects.filter(pk=self.thread_id, participants=user).aexists():
            await self.close(code=4403)
            return
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        try:
            content = json.loads(text_data)['message']
        except (TypeError, ValueError, KeyError):
            return
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            return
        message = await self.save_message(content.strip())
        if message:
            await self.channel_layer.group_send(self.group, {'type': 'chat.message', 'message': message.text,
                                                            'sender_id': message.sender_id,
                                                            'created_at': message.created_at.isoformat()})

    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event))

    @database_sync_to_async
    @transaction.atomic
    def save_message(self, text):
        user = self.scope['user']
        thread = ChatThread.objects.filter(pk=self.thread_id, participants=user).first()
        if thread:
            thread.updated_at = timezone.now()
            thread.save(update_fields=['updated_at'])
            return Message.objects.create(thread=thread, sender=user, text=text)
