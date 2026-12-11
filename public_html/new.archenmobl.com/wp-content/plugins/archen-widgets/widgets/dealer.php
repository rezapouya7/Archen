<?php
defined( 'ABSPATH' ) || exit;

class AW_Dealer extends AW_Base {
	public function get_name() { return 'aw-dealer'; }
	public function get_title() { return 'آرچن: همکاری'; }
	public function get_icon() { return 'eicon-form-horizontal'; }
	protected function register_controls() {
		$this->sec();
		$this->txt( 'anchor', 'شناسه‌ی بخش', 'dealers' );
		$this->txt( 'image', 'تصویر', [ 'url' => '' ], 'media' );
		$this->txt( 'tag', 'برچسب', 'همکاری' );
		$this->txt( 'title', 'عنوان (<em>کلمه</em> = زرد)', 'برای <em>فروشگاه‌ها</em> و پروژه‌ها', 'area' );
		$this->txt( 'text', 'متن', 'محصولات آرچن را با قیمت عمده و مستقیم از تولیدی تهیه کنید: کاتالوگ کامل، قیمت ویژه‌ی همکار و ساخت سفارشی برای هتل و دفتر.', 'area' );
		$this->txt( 'types', 'گزینه‌های «نوع همکاری» (هر خط یکی)', "خرید عمده\nنمایندگی فروش\nپروژه‌ی سفارشی", 'area' );
		$this->txt( 'button', 'متن دکمه', 'دریافت کاتالوگ همکار' );
		$this->txt( 'success', 'پیام بعد از ارسال', 'درخواست شما ثبت شد. همکاران ما به‌زودی تماس می‌گیرند.', 'area' );
		$this->txt( 'to', 'ایمیل دریافت درخواست‌ها (خالی = ایمیل مدیر)', '' );
		$this->end_controls_section();
	}
	protected function render() {
		$s  = $this->get_settings_for_display();
		$id = 'df-' . $this->get_id();
		$recipient = sanitize_email( (string) ( $s['to'] ?? '' ) );
		$types = array_filter( array_map( 'trim', explode( "\n", (string) $s['types'] ) ) );
		?>
		<div class="aw"><section<?php echo $this->anchor( $s ); // phpcs:ignore ?>><div class="in"><div class="dealer rv z">
			<div class="ph"><?php echo aw_img( $s['image'], wp_strip_all_tags( $s['title'] ), 'loading="lazy"' ); // phpcs:ignore ?></div>
			<div class="txt">
				<?php if ( $s['tag'] ) : ?><span class="tag" style="align-self:flex-start"><?php echo esc_html( $s['tag'] ); ?></span><?php endif; ?>
				<h2><?php echo aw_kses( $s['title'] ); // phpcs:ignore ?></h2>
				<p><?php echo esc_html( $s['text'] ); ?></p>
				<form class="df aw-df" data-to="<?php echo esc_attr( $recipient ); ?>" data-to-nonce="<?php echo esc_attr( wp_create_nonce( 'aw_dealer_recipient|' . $recipient ) ); ?>" data-ok="<?php echo esc_attr( $s['success'] ); ?>">
					<label for="<?php echo esc_attr( $id ); ?>-1">نام فروشگاه یا شرکت<input id="<?php echo esc_attr( $id ); ?>-1" name="shop" required></label>
					<label for="<?php echo esc_attr( $id ); ?>-2">شهر<input id="<?php echo esc_attr( $id ); ?>-2" name="city" required></label>
					<label for="<?php echo esc_attr( $id ); ?>-3">شماره‌ی تماس<input id="<?php echo esc_attr( $id ); ?>-3" name="phone" required inputmode="tel" dir="ltr"></label>
					<label for="<?php echo esc_attr( $id ); ?>-4">نوع همکاری<select id="<?php echo esc_attr( $id ); ?>-4" name="type"><?php foreach ( $types as $t ) { echo '<option>' . esc_html( $t ) . '</option>'; } ?></select></label>
					<button class="btn full" type="submit"><?php echo esc_html( $s['button'] ); ?></button>
					<div class="sent full" aria-live="polite"></div>
				</form>
			</div>
		</div></div></section></div>
		<?php
	}
}
