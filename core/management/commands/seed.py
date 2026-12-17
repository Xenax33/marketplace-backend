import random
from datetime import timedelta
from decimal import Decimal
from urllib.request import urlopen

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from faker import Faker

from cart.cart import Cart
from cart.models import CartItem
from chat.models import Conversation, Message
from core.exceptions import ConflictError
from notifications.models import Notification
from orders.models import Order, OrderItem, OrderStatusHistory
from payments import gateway
from payments.models import Payment
from products.models import Category, Product, ProductImage
from reviews.models import Review
from users.constants import RESERVED_EMAIL_DOMAIN
from users.models import OTP, Address, User
from wishlist.models import WishlistItem

SEED_PREFIX = 'seed_'
SEED_EMAIL_DOMAIN = RESERVED_EMAIL_DOMAIN
SEED_EMAIL_SUFFIX = f'@{SEED_EMAIL_DOMAIN}'
SEED_PHONE_PREFIX = '+1650555'
DEMO_USERNAME = 'seed_demo'
DEMO_EMAIL = f'demo{SEED_EMAIL_SUFFIX}'
SEED_PASSWORD = 'Marketplace-2026!'
PRODUCT_IMAGE_COUNT = 30
AVATAR_COUNT = 12
CITIES = (
    'Lahore',
    'Karachi',
    'Islamabad',
    'Rawalpindi',
    'Faisalabad',
    'Multan',
    'Peshawar',
)
CATEGORY_ITEMS = {
    'electronics': (
        ('Sony WH-1000XM5 headphones', 150, 350),
        ('Dell 27-inch monitor', 120, 300),
        ('iPad Air', 300, 600),
        ('Canon EOS M50 camera', 400, 800),
        ('PlayStation 5', 350, 550),
        ('Bose SoundLink speaker', 60, 180),
    ),
    'mobile-phones': (
        ('iPhone 14 Pro', 600, 950),
        ('Samsung Galaxy S23', 450, 800),
        ('Google Pixel 8', 400, 700),
        ('OnePlus 11', 300, 550),
        ('Xiaomi Redmi Note 13', 120, 250),
    ),
    'vehicles': (
        ('Honda CD 70 motorcycle', 600, 1200),
        ('Toyota Corolla 2018', 9000, 16000),
        ('Suzuki Alto 2021', 5000, 9000),
        ('Yamaha YBR 125', 1000, 2200),
        ('Mountain bike', 150, 600),
    ),
    'property': (
        ('2-bedroom apartment', 20000, 90000),
        ('Studio flat', 15000, 45000),
        ('Office space', 30000, 120000),
        ('5 marla house', 40000, 150000),
    ),
    'home-furniture': (
        ('Oak dining table', 150, 600),
        ('3-seater sofa', 200, 900),
        ('King size bed', 250, 1000),
        ('Ergonomic office chair', 80, 350),
        ('Bookshelf', 40, 200),
    ),
    'fashion': (
        ('Leather jacket', 60, 250),
        ('Running shoes', 30, 150),
        ('Wool coat', 70, 300),
        ('Handbag', 40, 400),
        ('Silk scarf', 15, 80),
    ),
    'books': (
        ('Clean Code', 10, 40),
        ('The Pragmatic Programmer', 15, 45),
        ('Atomic Habits', 8, 25),
        ('Harry Potter box set', 40, 120),
        ('Python Crash Course', 12, 40),
    ),
    'sports-hobbies': (
        ('Cricket bat', 25, 150),
        ('Football', 10, 50),
        ('Yoga mat', 10, 60),
        ('Acoustic guitar', 80, 400),
        ('Dumbbell set', 30, 200),
    ),
    'kids': (
        ('Baby stroller', 60, 300),
        ('LEGO set', 20, 150),
        ('Kids bicycle', 40, 180),
        ('Car seat', 50, 250),
        ('Wooden toy kitchen', 40, 160),
    ),
    'other': (
        ('Vintage typewriter', 60, 300),
        ('Board game collection', 20, 120),
        ('Coffee machine', 50, 400),
        ('Camping tent', 40, 250),
        ('Sewing machine', 60, 300),
    ),
}
PRODUCT_ADJECTIVES = (
    'Like new',
    'Barely used',
    'Great condition',
    'Well kept',
    'Almost new',
    'Lightly used',
)
REVIEW_COMMENTS = (
    'Item exactly as described, fast delivery.',
    'Great seller, well packed and on time.',
    'Good condition, a few small scratches.',
    'Smooth deal, would buy again.',
    'Took a while to ship but the item is fine.',
    'Friendly seller and quick replies.',
)
CHAT_OPENERS = (
    'Hi, is this still available?',
    'What is the lowest price you can do?',
    'Can you share more photos?',
    'Is delivery possible to my city?',
)
CHAT_REPLIES = (
    'Yes, it is still available.',
    'I can do a small discount if you pick it up.',
    'Sure, sending more photos soon.',
    'Delivery is possible, it takes 2-3 days.',
    'It has been used for about six months.',
)
FINAL_STATUSES = (
    Order.Status.PENDING,
    Order.Status.CONFIRMED,
    Order.Status.DISPATCHED,
    Order.Status.DELIVERED,
    Order.Status.DELIVERED,
    Order.Status.DELIVERED,
    Order.Status.CANCELLED,
)
STATUS_PATH = (
    Order.Status.CONFIRMED,
    Order.Status.DISPATCHED,
    Order.Status.DELIVERED,
)


class Command(BaseCommand):
    help = 'Replace previously seeded demo data with a fresh set (DEBUG only).'

    def add_arguments(self, parser):
        parser.add_argument('--users', type=int, default=20)
        parser.add_argument('--products', type=int, default=100)
        parser.add_argument('--orders', type=int, default=40)
        parser.add_argument('--conversations', type=int, default=25)
        parser.add_argument('--random-seed', type=int, default=42)
        parser.add_argument(
            '--no-images',
            action='store_true',
            help='Skip image downloads; products and avatars get no image.',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Also delete orders and chats shared with real users.',
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Seeding is only allowed with DEBUG=True.')
        if options['users'] < 2:
            raise CommandError('--users must be at least 2.')
        for count_option in ('products', 'orders', 'conversations'):
            if options[count_option] < 0:
                raise CommandError(f'--{count_option} cannot be negative.')

        seed_user_ids = list(
            User.all_objects.filter(
                email__endswith=SEED_EMAIL_SUFFIX
            ).values_list('pk', flat=True)
        )
        shared_orders, shared_chats = self.count_shared_with_real_users(
            seed_user_ids
        )
        if (shared_orders or shared_chats) and not options['force']:
            raise CommandError(
                f'Re-seeding would delete {shared_orders} order(s) and '
                f'{shared_chats} conversation(s) shared with real users. '
                'Run with --force to delete them anyway.'
            )

        random.seed(options['random_seed'])
        self.faker = Faker()
        self.faker.seed_instance(options['random_seed'])

        images, avatars = [], []
        if not options['no_images']:
            self.stdout.write('Downloading image pool to local media...')
            images = self.store_pool(
                'products', 'jpg', PRODUCT_IMAGE_COUNT, self.product_url
            )
            avatars = self.store_pool(
                'avatars', 'png', AVATAR_COUNT, self.avatar_url
            )

        with transaction.atomic():
            removed = self.remove_seed_data(seed_user_ids)
            users = self.create_users(options['users'], avatars)
            products = self.create_products(options['products'], users, images)
            orders = self.create_orders(options['orders'], users)
            self.fill_carts(users)
            self.fill_wishlists(users)
            conversations = self.create_conversations(
                options['conversations'], users
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Removed {removed} previous seed users. Created '
                f'{len(users)} users, {len(products)} products, '
                f'{len(orders)} orders, {len(conversations)} conversations. '
                f'Log in as {DEMO_EMAIL} (the code is emailed; with the '
                f'console email backend it is printed in the runserver '
                f'console); admin password for seed users: '
                f'{SEED_PASSWORD}'
            )
        )

    def product_url(self, index):
        return f'https://picsum.photos/seed/marketplace-{index}/800/600'

    def avatar_url(self, index):
        return (
            'https://api.dicebear.com/9.x/thumbs/png'
            f'?seed=seed-avatar-{index}&size=256'
        )

    def store_pool(self, folder, extension, count, url_for):
        names = []
        for index in range(count):
            name = f'{folder}/seed-{index}.{extension}'
            if not default_storage.exists(name):
                with urlopen(url_for(index), timeout=30) as response:
                    name = default_storage.save(
                        name, ContentFile(response.read())
                    )
            names.append(name)
        return names

    def count_shared_with_real_users(self, user_ids):
        buyer_is_seed = Q(buyer_id__in=user_ids)
        seller_is_seed = Q(seller_id__in=user_ids)
        shared_orders = Order.all_objects.filter(
            (buyer_is_seed & ~seller_is_seed)
            | (seller_is_seed & ~buyer_is_seed)
        ).count()
        product_seller_is_seed = Q(product__seller_id__in=user_ids)
        shared_chats = Conversation.all_objects.filter(
            (buyer_is_seed & ~product_seller_is_seed)
            | (product_seller_is_seed & ~buyer_is_seed)
        ).count()
        return shared_orders, shared_chats

    def remove_seed_data(self, user_ids):
        involves_seed_order = Q(order__buyer_id__in=user_ids) | Q(
            order__seller_id__in=user_ids
        )
        involves_seed_chat = Q(conversation__buyer_id__in=user_ids) | Q(
            conversation__product__seller_id__in=user_ids
        )
        Notification.all_objects.filter(
            recipient_id__in=user_ids
        ).hard_delete()
        Message.all_objects.filter(involves_seed_chat).hard_delete()
        Conversation.all_objects.filter(
            Q(buyer_id__in=user_ids) | Q(product__seller_id__in=user_ids)
        ).hard_delete()
        Review.all_objects.filter(involves_seed_order).hard_delete()
        Payment.all_objects.filter(involves_seed_order).hard_delete()
        OrderStatusHistory.all_objects.filter(
            involves_seed_order
        ).hard_delete()
        OrderItem.all_objects.filter(involves_seed_order).hard_delete()
        Order.all_objects.filter(
            Q(buyer_id__in=user_ids) | Q(seller_id__in=user_ids)
        ).hard_delete()
        WishlistItem.all_objects.filter(
            Q(user_id__in=user_ids) | Q(product__seller_id__in=user_ids)
        ).hard_delete()
        CartItem.all_objects.filter(
            Q(user_id__in=user_ids) | Q(product__seller_id__in=user_ids)
        ).hard_delete()
        ProductImage.all_objects.filter(
            product__seller_id__in=user_ids
        ).hard_delete()
        Product.all_objects.filter(seller_id__in=user_ids).hard_delete()
        Address.all_objects.filter(user_id__in=user_ids).hard_delete()
        seed_emails = User.all_objects.filter(pk__in=user_ids).values('email')
        OTP.all_objects.filter(email__in=seed_emails).hard_delete()
        User.all_objects.filter(pk__in=user_ids).hard_delete()
        return len(user_ids)

    def create_users(self, count, avatars):
        users = []
        for index in range(count):
            first_name = self.faker.first_name()
            last_name = self.faker.last_name()
            if index == 0:
                username, email = DEMO_USERNAME, DEMO_EMAIL
            else:
                username = f'{SEED_PREFIX}{first_name.lower()}{index}'
                email = f'user{index:02d}{SEED_EMAIL_SUFFIX}'
            user = User.objects.create_user(
                email=email,
                phone_number=f'{SEED_PHONE_PREFIX}{index:04d}',
                username=self.available_username(username),
                password=SEED_PASSWORD,
                first_name=first_name,
                last_name=last_name,
                bio=self.faker.sentence(nb_words=12),
                email_verified_at=timezone.now(),
                avatar=random.choice(avatars) if avatars else None,
            )
            self.create_address(user)
            users.append(user)
        return users

    def available_username(self, username):
        candidate, suffix = username, 1
        while User.all_objects.filter(username__iexact=candidate).exists():
            candidate = f'{username}_{suffix}'
            suffix += 1
        return candidate

    def create_address(self, user):
        Address.objects.create_for_user(
            user,
            full_name=user.get_full_name(),
            phone_number=user.phone_number,
            line1=self.faker.street_address(),
            city=random.choice(CITIES),
            postal_code=self.faker.postcode(),
            country='PK',
        )

    def create_products(self, count, users, images):
        categories = {
            category.slug: category
            for category in Category.objects.filter(slug__in=CATEGORY_ITEMS)
        }
        products = []
        now = timezone.now()
        for _ in range(count):
            slug = random.choice(tuple(categories))
            item, min_price, max_price = random.choice(CATEGORY_ITEMS[slug])
            product = Product.objects.create(
                seller=random.choice(users),
                category=categories[slug],
                title=f'{random.choice(PRODUCT_ADJECTIVES)} {item}',
                description=self.faker.paragraph(nb_sentences=4),
                price=Decimal(random.randint(min_price, max_price)),
                quantity=random.randint(1, 5),
                condition=random.choice(Product.Condition.values),
                city=random.choice(CITIES),
                status=(
                    Product.Status.HIDDEN
                    if random.random() < 0.1
                    else Product.Status.ACTIVE
                ),
            )
            Product.objects.filter(pk=product.pk).update(
                created_at=now
                - timedelta(minutes=random.randint(0, 60 * 24 * 60))
            )
            for position, image in enumerate(
                random.sample(images, k=min(len(images), random.randint(1, 3)))
            ):
                ProductImage.objects.create(
                    product=product, image=image, position=position
                )
            products.append(product)
        return products

    def available_products(self, buyer):
        return list(
            Product.objects.browsable()
            .filter(
                seller__email__endswith=SEED_EMAIL_SUFFIX,
                quantity__gt=0,
            )
            .exclude(seller_id=buyer.pk)
        )

    def create_orders(self, count, users):
        orders = []
        for _ in range(count):
            buyer = random.choice(users)
            choices = self.available_products(buyer)
            if not choices:
                continue
            CartItem.objects.filter(user_id=buyer.pk).delete()
            for product in random.sample(choices, k=min(len(choices), 2)):
                CartItem.objects.add(buyer, product, 1)
            method = random.choice(Payment.Method.values)
            try:
                placed = Order.objects.checkout(
                    buyer=buyer,
                    payment_method=method,
                    expected_total=Cart.for_user(buyer).total,
                    card={'number': gateway.TEST_CARD_NUMBER},
                )
            except ValidationError, ConflictError:
                continue
            for order in placed:
                self.advance(order)
                orders.append(order)
        return orders

    def advance(self, order):
        target = random.choice(FINAL_STATUSES)
        if target == Order.Status.CANCELLED:
            order.change_status(
                Order.Status.CANCELLED, order.buyer, Order.BUYER_TRANSITIONS
            )
            return
        if target == Order.Status.PENDING:
            return
        for status in STATUS_PATH[: STATUS_PATH.index(target) + 1]:
            order.change_status(status, order.seller, Order.SELLER_TRANSITIONS)
        if target == Order.Status.DELIVERED and random.random() < 0.75:
            Review.objects.create_for_order(
                order,
                rating=random.choice((3, 4, 4, 5, 5, 5)),
                comment=random.choice(REVIEW_COMMENTS),
            )

    def fill_carts(self, users):
        for buyer in random.sample(users, k=min(len(users), 5)):
            CartItem.objects.filter(user_id=buyer.pk).delete()
            choices = self.available_products(buyer)
            for product in random.sample(choices, k=min(len(choices), 3)):
                CartItem.objects.add(buyer, product, 1)

    def fill_wishlists(self, users):
        for user in random.sample(users, k=min(len(users), 5)):
            choices = self.available_products(user)
            for product in random.sample(
                choices, k=min(len(choices), random.randint(2, 4))
            ):
                WishlistItem.objects.add(user, product)

    def create_conversations(self, count, users):
        conversations = []
        for _ in range(count):
            buyer = random.choice(users)
            choices = self.available_products(buyer)
            if not choices:
                continue
            product = random.choice(choices)
            conversation = Conversation.objects.start(
                buyer, product, random.choice(CHAT_OPENERS)
            )
            for turn in range(random.randint(0, 4)):
                sender = product.seller if turn % 2 == 0 else buyer
                body = (
                    random.choice(CHAT_REPLIES)
                    if sender == product.seller
                    else self.faker.sentence(nb_words=8)
                )
                conversation.send_message(sender, body)
            if random.random() < 0.5:
                conversation.mark_read_for(product.seller)
            conversations.append(conversation)
        return conversations
