from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods

from core.constants import POSTS_BY_PAGE
from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Post, User


def published_filter():
    return Q(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True,
    )


def post_entries():
    return Post.objects.select_related(
        'author', 'category', 'location',
    ).annotate(comment_count=Count('comments')).order_by('-pub_date', '-pk')


def visible_posts(user):
    public = published_filter()
    if user.is_authenticated:
        public |= Q(author_id=user.pk)
    return post_entries().filter(public)


def paginate(request, posts):
    return {'page_obj': Paginator(posts, POSTS_BY_PAGE).get_page(
        request.GET.get('page')
    )}


def index(request):
    return render(
        request, 'blog/index.html',
        paginate(request, post_entries().filter(published_filter())),
    )


def post_detail(request, post_id):
    post = get_object_or_404(visible_posts(request.user), pk=post_id)
    return render_detail(request, post, CommentForm())


def render_detail(request, post, form):
    return render(request, 'blog/detail.html', {
        'post': post,
        'comments': post.comments.select_related('author'),
        'form': form,
    })


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True,
    )
    posts = post_entries().filter(published_filter(), category=category)
    return render(request, 'blog/category.html', {
        'category': category, **paginate(request, posts),
    })


def profile(request, username):
    author = get_object_or_404(User, username=username)
    posts = visible_posts(request.user).filter(author=author)
    return render(request, 'blog/profile.html', {
        'profile': author, **paginate(request, posts),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def edit_profile(request):
    form = ProfileForm(
        request.POST if request.method == 'POST' else None,
        instance=request.user,
    )
    if form.is_valid():
        author = form.save()
        return redirect('blog:profile', username=author.username)
    return render(request, 'blog/user.html', {'form': form})


@login_required
@require_http_methods(['GET', 'POST'])
def create_post(request):
    form = PostForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
    )
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
@require_http_methods(['GET', 'POST'])
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    form = PostForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=post,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/create.html', {'form': form})


@login_required
@require_http_methods(['GET', 'POST'])
def delete_post(request, post_id):
    post = get_object_or_404(post_entries(), pk=post_id)
    if (
        post.author_id != request.user.pk
        and not request.user.has_perm('blog.delete_post')
    ):
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:index')
    return render(
        request, 'blog/create.html', {'form': PostForm(instance=post)},
    )


@login_required
@require_POST
def add_comment(request, post_id):
    post = get_object_or_404(visible_posts(request.user), pk=post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render_detail(request, post, form)


@login_required
@require_http_methods(['GET', 'POST'])
def edit_comment(request, post_id, comment_id):
    post = get_object_or_404(visible_posts(request.user), pk=post_id)
    comment = get_object_or_404(post.comments, pk=comment_id)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    form = CommentForm(
        request.POST if request.method == 'POST' else None,
        instance=comment,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {
        'comment': comment, 'form': form,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def delete_comment(request, post_id, comment_id):
    posts = (
        post_entries()
        if request.user.has_perm('blog.delete_comment')
        else visible_posts(request.user)
    )
    post = get_object_or_404(posts, pk=post_id)
    comment = get_object_or_404(post.comments, pk=comment_id)
    if (
        comment.author_id != request.user.pk
        and not request.user.has_perm('blog.delete_comment')
    ):
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})
