from uuid import uuid4

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.api_errors import ErrorSerializer, RequestError

from .guest_votes import guest_voter, set_guest_voter
from .models import FAQAnswer, FAQPost, FAQVote


class VoteSerializer(serializers.Serializer):
    viewer_has_voted = serializers.BooleanField()
    vote_count = serializers.IntegerField(min_value=0)


class FAQVoteView(APIView):
    permission_classes = [AllowAny]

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
        guest = new_guest = None
        if request.user.is_authenticated:
            voter = {"user": request.user}
        else:
            SessionAuthentication().enforce_csrf(request)
            guest = guest_voter(request)
            if guest is None:
                new_guest = guest = str(uuid4())
            voter = {"guest": guest}
        post = get_object_or_404(FAQPost.objects.published().select_for_update(), answers__pk=pk)
        answer = get_object_or_404(
            FAQAnswer.objects.select_for_update(), pk=pk, post=post, moderation_status=FAQAnswer.Status.APPROVED,
        )
        if request.user.is_authenticated and answer.author_id == request.user.pk:
            raise RequestError(403, "self_vote", "You cannot vote on your own answer.")
        if active:
            FAQVote.objects.get_or_create(answer=answer, **voter)
        else:
            answer.votes.filter(**voter).delete()
        response = Response({"viewer_has_voted": active, "vote_count": answer.votes.count()})
        response["Cache-Control"] = "private, no-store"
        if new_guest:
            set_guest_voter(response, new_guest)
        return response
