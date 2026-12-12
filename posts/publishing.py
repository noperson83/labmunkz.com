from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import Post


@login_required
@require_POST
def unpublish_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    admin = request.user.is_staff and request.user.has_perm('posts.change_post')
    if not request.user.is_active or (post.author_id != request.user.pk and not admin):
        raise PermissionDenied
    post.is_public = False
    post.save(update_fields=['is_public', 'updated_at'])
    messages.success(request, 'Post removed from the public feed.')
    return redirect(reverse('home:home') + '#feed')
