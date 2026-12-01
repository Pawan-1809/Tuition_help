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
        self.delivered_through = None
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
            payload = json.loads(text_data)
            if not isinstance(payload, dict):
                return
            if 'resume_after' in payload:
                after = payload['resume_after']
                if type(after) is int and 0 <= after < 2**63:
                    self.delivered_through = after
                    await self.send_missing()
                    await self.send(text_data=json.dumps({'type': 'chat.resumed'}))
                return
            if 'read_through' in payload:
                through = payload['read_through']
                if type(through) is int and 0 < through < 2**63 and await self.mark_read(through):
                    await self.channel_layer.group_send(f"inbox_{self.scope['user'].pk}", {'type': 'inbox.changed'})
                return
            content = payload['message']
        except (TypeError, ValueError, KeyError):
            return
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            return
        message = await self.save_message(content.strip())
        if message:
            await self.channel_layer.group_send(self.group, {'type': 'chat.message', 'message': message.text,
                                                            'sender_id': message.sender_id, 'id': message.pk,
                                                            'created_at': message.created_at.isoformat()})

            async for recipient in ChatThread.objects.filter(pk=self.thread_id).values_list('participants__pk', flat=True):
                if recipient != message.sender_id:
                    await self.channel_layer.group_send(f'inbox_{recipient}', {'type': 'inbox.changed'})

    @database_sync_to_async
    def mark_read(self, through):
        user = self.scope['user']
        return Message.objects.filter(thread_id=self.thread_id, thread__participants=user, pk__lte=through,
                                      is_read=False).exclude(sender=user).update(is_read=True)

    async def chat_message(self, event):
        if self.delivered_through is not None:
            if event['id'] <= self.delivered_through:
                return
            if event['id'] != self.delivered_through + 1:
                await self.send_missing(up_to=event['id'])
                return
            self.delivered_through = event['id']
        await self.send(text_data=json.dumps(event))

    async def send_missing(self, up_to=None):
        messages = Message.objects.filter(thread_id=self.thread_id, thread__participants=self.scope['user'],
                                          pk__gt=self.delivered_through).order_by('pk')
        if up_to is not None:
            messages = messages.filter(pk__lte=up_to)
        async for message in messages.aiterator(chunk_size=100):
            await self.send(text_data=json.dumps({'type': 'chat.message', 'message': message.text, 'id': message.pk,
                                                  'sender_id': message.sender_id, 'created_at': message.created_at.isoformat()}))
            self.delivered_through = message.pk

    @database_sync_to_async
    @transaction.atomic
    def save_message(self, text):
        user = self.scope['user']
        thread = ChatThread.objects.filter(pk=self.thread_id, participants=user).first()
        if thread:
            thread.updated_at = timezone.now()
            thread.save(update_fields=['updated_at'])
            return Message.objects.create(thread=thread, sender=user, text=text)


class InboxConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope['user']
        if not user.is_authenticated:
            await self.close(code=4403)
            return
        self.group = f'inbox_{user.pk}'
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.inbox_changed({})

    async def disconnect(self, code):
        if hasattr(self, 'group'):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def inbox_changed(self, event):
        user = self.scope['user']
        count = await Message.objects.filter(thread__participants=user, is_read=False).exclude(sender=user).acount()
        await self.send(text_data=json.dumps({'unread': count}))
