<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Visit extends AW_Base {
	public function get_name() { return 'aw-visit'; }
	public function get_title() { return 'آرچن: بازدید و تماس'; }
	public function get_icon() { return 'eicon-map-pin'; }
	protected function register_controls() {
		$this->sec();
		$this->txt( 'anchor', 'شناسه‌ی بخش', 'visit' );
		$this->txt( 'tag', 'برچسب', 'بازدید از کارگاه' );
		$this->txt( 'title', 'عنوان', 'از نزدیک <em>ببینید و لمس کنید</em>', 'area' );
		$r = new Repeater();
		$r->add_control( 'label', [ 'label' => 'عنوان', 'type' => CM::TEXT, 'default' => '' ] );
		$r->add_control( 'value', [ 'label' => 'مقدار', 'type' => CM::TEXTAREA, 'rows' => 2, 'default' => '' ] );
		$r->add_control( 'link', [ 'label' => 'لینک (مثلاً tel:+98...)', 'type' => CM::URL, 'default' => [ 'url' => '' ] ] );
		$r->add_control( 'ltr', [ 'label' => 'چپ‌به‌راست (شماره/آیدی)', 'type' => CM::SWITCHER, 'return_value' => 'yes' ] );
		$r->add_control( 'wide', [ 'label' => 'تمام‌عرض', 'type' => CM::SWITCHER, 'return_value' => 'yes' ] );
		$this->rep( 'items', 'اطلاعات', $r, [
			[ 'label' => 'نشانی', 'value' => 'آزادراه کرج–قزوین، بعد از کارخانه ماموت، خروجی کوهسار، میدان کشاورز، پلاک ۱۱۰', 'wide' => 'yes' ],
			[ 'label' => 'ساعت کاری', 'value' => 'هر روز ۹ تا ۲۰' ],
			[ 'label' => 'اینستاگرام', 'value' => 'archencompany.official', 'ltr' => 'yes', 'link' => [ 'url' => 'https://instagram.com/archencompany.official', 'is_external' => 'on' ] ],
			[ 'label' => 'تلفن کارگاه', 'value' => '۰۲۶ ۴۴۶۹ ۰۱۲۳', 'ltr' => 'yes', 'link' => [ 'url' => 'tel:+982644690123' ] ],
			[ 'label' => 'موبایل و واتساپ', 'value' => '۰۹۱۲ ۸۶۳ ۶۷۲۵', 'ltr' => 'yes', 'link' => [ 'url' => 'tel:+989128636725' ] ],
		], '{{{ label }}}' );
		$this->txt( 'b1', 'دکمه‌ی واتساپ', 'هماهنگی بازدید' );
		$this->txt( 'b1_msg', 'پیام واتساپ', 'سلام، می‌خواستم برای بازدید از کارگاه هماهنگ کنم.', 'area' );
		$this->txt( 'b2', 'دکمه‌ی دوم', 'مسیریابی در بلد' );
		$this->txt( 'b2_link', 'لینک دکمه‌ی دوم', [ 'url' => 'https://balad.ir/p/مبل-ارچن_manufacturer-and-producer-2Ai2LtIXUdLXwi', 'is_external' => 'on' ], 'url' );
		$this->txt( 'image', 'تصویر', [ 'url' => '' ], 'media' );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		echo '<div class="aw"><section style="padding-top:0"' . $this->anchor( $s ) . '><div class="in vgrid"><div class="rv r">'; // phpcs:ignore
		if ( $s['tag'] ) { echo '<span class="tag">' . esc_html( $s['tag'] ) . '</span>'; }
		echo '<h2>' . aw_kses( $s['title'] ) . '</h2><div class="info">'; // phpcs:ignore
		foreach ( (array) $s['items'] as $it ) {
			$v = '<b' . ( 'yes' === ( $it['ltr'] ?? '' ) ? ' dir="ltr" style="display:inline-block"' : '' ) . '>' . esc_html( $it['value'] ) . '</b>';
			if ( ! empty( $it['link']['url'] ) ) { $v = '<a ' . aw_link_attrs( $it['link'] ) . '>' . $v . '</a>'; }
			echo '<div' . ( 'yes' === ( $it['wide'] ?? '' ) ? ' class="w"' : '' ) . '><small>' . esc_html( $it['label'] ) . '</small>' . $v . '</div>'; // phpcs:ignore
		}
		echo '</div><div class="actions" style="margin-top:22px;animation:none">';
		if ( $s['b1'] ) { echo '<a class="btn" href="' . esc_url( aw_wa( $s['b1_msg'] ) ) . '" target="_blank" rel="noopener">' . esc_html( $s['b1'] ) . '</a>'; }
		if ( $s['b2'] ) { echo '<a class="btn ghost" ' . aw_link_attrs( $s['b2_link'] ) . '>' . esc_html( $s['b2'] ) . '</a>'; } // phpcs:ignore
		echo '</div></div><div class="vmedia ph rv l">' . aw_img( $s['image'], wp_strip_all_tags( $s['title'] ), 'loading="lazy"' ) . '</div></div></section></div>'; // phpcs:ignore
	}
}
