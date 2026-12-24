from django.shortcuts import render,HttpResponse,redirect,get_object_or_404
from django.contrib.auth.models import User
from .models import *
from django.contrib.auth import authenticate,login,logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.conf import settings
from django.db.utils import IntegrityError
from django.contrib import messages
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.views.decorators.http import require_POST
import random
import string


# Status values used by Requested_users_status
WAITING, ACCEPTED, DECLINED = 0, 1, -1


def upcoming_trips():
    return (Request.objects
            .filter(trip_date_time__date__gte=timezone.localdate())
            .select_related('request_owner')
            .order_by('trip_date_time'))


def people_by_user(user_ids):
    people = Person.objects.filter(user_cred_id__in=set(user_ids))
    return {person.user_cred_id_id: person for person in people}


def attach_riders(trips):
    """Give each trip its accepted riders and the number of people still waiting."""
    trips = list(trips)
    by_id = {trip.id: trip for trip in trips}
    for trip in trips:
        trip.riders, trip.waiting = [], 0
    statuses = list(Requested_users_status.objects
                    .filter(request__in=trips).prefetch_related('user'))
    people = people_by_user(u.id for s in statuses for u in s.user.all())
    for status in statuses:
        trip = by_id[status.request_id]
        if status.status == WAITING:
            trip.waiting += 1
        elif status.status == ACCEPTED:
            for user in status.user.all():
                trip.riders.append({'user': user, 'person': people.get(user.id)})
    for trip in trips:
        # One column per open seat, until there are too many to read.
        few = 1 + len(trip.riders) + trip.no_passengers <= 6
        trip.open_columns = range(trip.no_passengers) if few else None
    return trips


def trip_url(trip):
    return f"{reverse('myrequests_single')}?request_id={trip.id}"


# Create your views here.
def landing(request):
    trips = upcoming_trips().filter(no_passengers__gt=0)[:9]
    return render(request,'users/landing.html', {'trips': trips})
def login_view(request):
    if request.method == "POST":
        usern = request.POST['username']
        passw = request.POST['password']
        user = authenticate(username=usern,password=passw)
        if user is not None:
            login(request,user)
            if request.user.is_authenticated:
                return redirect('home')
            else:
                messages.warning(request,"Please check your password")
                return render(request,'users/login.html')
        else:
            messages.warning(request,"Please check your password")
            return render(request,'users/login.html')

    return render(request,'users/login.html')
def signup(request):
    if request.method == "POST":
        username = request.POST['username']
        email = request.POST['email']
        password1 = request.POST['password1']
        password2 = request.POST['password2']
        if password1 != password2:
            messages.warning(request,"Please check your password")
            return render(request,'users/signup.html')
        else:
            try:
                myuser = User.objects.create_user(username,email,password1)
                myuser.save()
                request.session['user_id'] = myuser.id

            except IntegrityError as e:
                messages.warning(request,"User already exists")
                return render(request,'users/signup.html')

            return redirect('createprofile')
    return render(request,'users/signup.html')

def createprofile(request):
    if request.method == "POST":
        name = request.POST['name']
        age = request.POST['age']
        gender = request.POST['gender']
        phone = request.POST['phone'] 
        profile_picture = request.FILES['profile_picture']

        user_id = request.session.get('user_id') or request.user.id

        if user_id is None:
            messages.warning(request,"Failed to create profile")
            return redirect('login')


        person = Person(
            user_cred_id_id=user_id,
            name=name,
            age=age,
            gender=gender,
            phone=phone,
            profile_picture=profile_picture
        )
        person.save()
        request.session.pop('user_id', None)
        if not request.user.is_authenticated:
            login(request, person.user_cred_id)
        return redirect('home')
        
    return render(request, 'users/createprofile.html')

@login_required
def home(request):
    query = request.GET.get('q', '').strip()
    requests = upcoming_trips()
    if query:
        requests = requests.filter(desc__icontains=query)
    requests = list(requests)

    people = people_by_user(trip.request_owner_id for trip in requests)
    asked = {}
    for status in Requested_users_status.objects.filter(user=request.user, request__in=requests):
        asked[status.request_id] = status.status
    for trip in requests:
        trip.owner_person = people.get(trip.request_owner_id)
        trip.asked = asked.get(trip.id)
    return render(request, 'users/dashboard.html', {'requests': requests, 'query': query})

def addrequest(request):
    return HttpResponse("addrequest")

@login_required
def myrequests(request):
    user_id = request.user.id
    requests = attach_riders(Request.objects.filter(request_owner=user_id).order_by('trip_date_time'))
    today = timezone.localdate()
    for trip in requests:
        trip.is_past = timezone.localtime(trip.trip_date_time).date() < today
    requests.sort(key=lambda trip: trip.is_past)
    return render(request, 'users/myrequests_n.html', {'requests': requests})
    
#---------working---------
# def myrequests_single(request):
#     request_id = request.GET.get('request_id')
#     selected_request = get_object_or_404(Request, id=request_id)
#     messages = Message.objects.filter(request_id=selected_request)

#     return render(request, 'users/myrequests_single.html', {
#         'selected_request': selected_request,
#         'messages': messages,
#     })
#----------------------------

@login_required
def myrequests_single(request):
    request_id = request.GET.get('request_id')
    selected_request = get_object_or_404(Request, id=request_id, request_owner=request.user)
    attach_riders([selected_request])

    messages = Message.objects.filter(request_id=selected_request)
    senders = [msg.sender for msg in messages]
    statuses = Requested_users_status.objects.filter(user__in=senders, request=selected_request, status=0)

    valid_sender_ids = set(user.id for status in statuses for user in status.user.all())

    newmessages = [msg for msg in messages if msg.sender.id in valid_sender_ids]
    people = people_by_user(valid_sender_ids)
    for msg in newmessages:
        msg.person = people.get(msg.sender_id)

    return render(request, 'users/myrequests_single_n.html', {
        'selected_request': selected_request,
        'asks': newmessages,
    })


def answer_request(request, answer):
    """Accept or decline a waiting request. Only the trip's owner can answer."""
    message = get_object_or_404(
        Message, id=request.POST.get('message_id'), request_id__request_owner=request.user)
    trip = message.request_id
    with transaction.atomic():
        status = Requested_users_status.objects.filter(
            user=message.sender, request=trip, status=WAITING).first()
        if status is None:
            messages.warning(request, "That request was already answered.")
        elif answer == ACCEPTED and trip.no_passengers < 1:
            messages.warning(request, "This cab is full, so nobody else can join.")
        else:
            if answer == ACCEPTED:
                # Deduct the number of passengers by 1
                trip.no_passengers -= 1
                trip.save()
            status.status = answer
            status.save()
    return redirect(trip_url(trip))


@login_required
@require_POST
def accept_request(request):
    return answer_request(request, ACCEPTED)


@login_required
@require_POST
def decline_request(request):
    return answer_request(request, DECLINED)


@login_required
def sent_requests_status(request):
    asks = list(Requested_users_status.objects
                .filter(user=request.user)
                .select_related('request__request_owner')
                .order_by('request__trip_date_time'))
    people = people_by_user(ask.request.request_owner_id for ask in asks)
    for ask in asks:
        ask.owner_person = people.get(ask.request.request_owner_id)
    return render(request, 'users/sent_requests.html', {'asks': asks})

@login_required
def profile(request):
    user_id = request.user.id
    person = Person.objects.filter(user_cred_id=user_id).first()
    if person is None:
        return redirect('createprofile')
    return render(request, 'users/profile_n.html', {'person': person})

 # Import the form you need to create



@login_required
def editprofile(request):
    user_id = request.user.id
    person = Person.objects.filter(user_cred_id=user_id).first()
    if person is None:
        return redirect('createprofile')

    if request.method == 'POST':
        # Handle form submission
        person.name = request.POST['name']
        person.age = request.POST['age']
        person.gender = request.POST['gender']
        person.phone = request.POST['phone']

        # Handle the profile picture
        if 'profile_picture' in request.FILES:
            person.profile_picture = request.FILES['profile_picture']

        person.save()

        messages.success(request, 'Profile updated successfully!')
        return redirect('profile')  # Redirect to the same page or any other desired page after saving changes

    return render(request, 'users/editprofile.html', {'person': person})



@require_POST
def logout_view(request):
    logout(request)
    return redirect('landing')

@login_required
def addrequests(request):
    
    if request.method == 'POST':
        # Get data from the form
        trip_date_time = request.POST['trip_date_time']
        desc = request.POST['desc']
        no_passengers = request.POST['no_passengers']

        # Assuming request_owner should be the currently logged-in user
        request_owner = request.user

        # Create a new Request object
        new_request = Request(
            request_create_date=timezone.now(),
            trip_date_time=trip_date_time,
            desc=desc,
            no_passengers=no_passengers,
            request_owner=request_owner,
        )

        new_request.save()

        messages.success(request, 'Your trip is on the board.')
        return redirect('myrequests')  # Redirect to the same page or any other desired page after saving the request

    return render(request, 'users/addrequests.html')  # Replace 'your_template_name' with the actual template name




def reset_password(request):
    if request.method == "POST":
        email = request.POST.get('email')
        
        # Check if the email exists in the database
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            messages.warning(request, "Invalid email address. Please provide a valid email.")
            return render(request, 'users/resetpwd.html')

        # Generate a random password
        new_password = ''.join(random.choices(string.ascii_letters + string.digits, k=10))

        # Set the new password for the user
        user.set_password(new_password)
        user.save()

        # Send an email with the new password
        send_mail(
            'Password Reset',
            f'Your new password is: {new_password}',
            settings.EMAIL_HOST_USER,  # Sender's email address
            [email],  # Recipient's email address
            fail_silently=False,
        )

        messages.success(request, "An email with the new password has been sent to your email address.")
        return redirect('login')  # Redirect to the login page

    return render(request, 'users/resetpwd.html')


from django.http import JsonResponse
from .models import Message

@login_required
def send_message(request):
    """Ask to join a trip: stores the message and opens a waiting request."""
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    def reply(error=None, message=None):
        if is_ajax:
            if error:
                return JsonResponse({'status': 'error', 'message': error}, status=400)
            return JsonResponse({'status': 'success', 'message_id': message.id})
        if error:
            messages.warning(request, error)
        else:
            messages.success(request, 'Your request is on its way.')
        return redirect('home')

    if request.method != 'POST':
        return reply(error='Invalid request')

    trip = get_object_or_404(Request, id=request.POST.get('request_id'))
    message_text = request.POST.get('message', '').strip()

    if trip.request_owner_id == request.user.id:
        return reply(error='This is your own trip.')
    if trip.no_passengers < 1:
        return reply(error='This cab filled up. Try another trip.')
    if not message_text or len(message_text) > 100:
        return reply(error='Write a message of 1 to 100 characters.')
    if Requested_users_status.objects.filter(user=request.user, request=trip).exists():
        return reply(error='You already asked to join this trip.')

    with transaction.atomic():
        message = Message.objects.create(
            sender=request.user,
            receiver=trip.request_owner,
            request_id=trip,
            message=message_text,
            message_date=timezone.localdate(),
        )
        status = Requested_users_status.objects.create(request=trip, status=WAITING)
        status.user.add(request.user)
    return reply(message=message)
