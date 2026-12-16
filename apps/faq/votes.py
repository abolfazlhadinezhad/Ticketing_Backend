from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.api_errors import ErrorSerializer, RequestError

from .models import FAQAnswer, FAQPost, FAQVote


class VoteSerializer(serializers.Serializer):
    viewer_has_voted = serializers.BooleanField()
    vote_count = serializers.IntegerField(min_value=0)


class FAQVoteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: VoteSerializer, 401: ErrorSerializer, 403: ErrorSerializer, 404: ErrorSerializer})
    def put(self, request, pk):
        return self._change_vote(request, pk, active=True)

    @extend_schema(request=None, responses={200: VoteSerializer, 401: ErrorSerializer, 403: ErrorSerializer, 404: ErrorSerializer})
    def post(self, request, pk):
        return self._change_vote(request, pk, active=True)

    @extend_schema(responses={200: VoteSerializer, 401: ErrorSerializer, 403: ErrorSerializer, 404: ErrorSerializer})
    def delete(self, request, pk):
        return self._change_vote(request, pk, active=False)

    @transaction.atomic
    def _change_vote(self, request, pk, *, active):
        post = get_object_or_404(FAQPost.objects.published().select_for_update(), answers__pk=pk)
        answer = get_object_or_404(
            FAQAnswer.objects.select_for_update(), pk=pk, post=post, moderation_status=FAQAnswer.Status.APPROVED,
        )
        if answer.author_id == request.user.pk:
            raise RequestError(403, "self_vote", "You cannot vote on your own answer.")
        if active:
            FAQVote.objects.get_or_create(answer=answer, user=request.user)
        else:
            answer.votes.filter(user=request.user).delete()
        response = Response({"viewer_has_voted": active, "vote_count": answer.votes.count()})
        response["Cache-Control"] = "private, no-store"
        return response
